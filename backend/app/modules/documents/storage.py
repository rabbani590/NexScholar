"""Private file storage: a local folder for development and single servers, or S3. Keys are random and never shown to users."""  # noqa: E501

from __future__ import annotations

import asyncio
import os
import re
import uuid
from functools import lru_cache
from pathlib import Path

from app.config import settings

from .config import research_settings
from .errors import ResearchError

_KEY = re.compile(r"[a-z]+/[0-9a-f-]{36}/[0-9a-f]{32}(?:\.[a-z0-9]{1,5})?")


def new_key(area: str, owner_id, ext: str = "") -> str:
    return f"{area}/{uuid.UUID(str(owner_id))}/{uuid.uuid4().hex}{ext.lower()}"


def _checked(key: str) -> str:
    if not _KEY.fullmatch(key):
        raise ValueError("bad storage key")
    return key


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _put(self, key: str, data: bytes) -> None:
        p = self.root / _checked(key)
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = p.with_name(p.name + ".part")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as fh:
            fh.write(data)
        os.replace(tmp, p)

    def _get(self, key: str) -> bytes:
        try:
            return (self.root / _checked(key)).read_bytes()
        except FileNotFoundError as exc:
            raise ResearchError("file_not_found", "The stored file is missing.") from exc

    async def put(self, key, data):
        await asyncio.to_thread(self._put, key, data)

    async def get(self, key):
        return await asyncio.to_thread(self._get, key)

    async def delete(self, key):
        await asyncio.to_thread((self.root / _checked(key)).unlink, True)


class S3Storage:
    def __init__(self):
        import boto3

        self.bucket = settings.s3_bucket
        self.client = boto3.client(
            "s3",
            region_name=settings.s3_region or None,
            endpoint_url=settings.s3_endpoint_url or None,
            aws_access_key_id=settings.aws_access_key_id or None,
            aws_secret_access_key=settings.aws_secret_access_key or None,
        )
        kms = research_settings().s3_kms_key_id
        self.extra = (
            {"ServerSideEncryption": "aws:kms", "SSEKMSKeyId": kms}
            if kms
            else {"ServerSideEncryption": "AES256"}
        )

    async def put(self, key, data):
        await asyncio.to_thread(
            lambda: self.client.put_object(Bucket=self.bucket, Key=_checked(key), Body=data, **self.extra)
        )

    async def get(self, key):
        try:
            return await asyncio.to_thread(
                lambda: self.client.get_object(Bucket=self.bucket, Key=_checked(key))["Body"].read()
            )
        except self.client.exceptions.NoSuchKey as exc:
            raise ResearchError("file_not_found", "The stored file is missing.") from exc

    async def delete(self, key):
        await asyncio.to_thread(lambda: self.client.delete_object(Bucket=self.bucket, Key=_checked(key)))


@lru_cache
def storage() -> LocalStorage | S3Storage:
    return S3Storage() if settings.s3_bucket else LocalStorage(research_settings().storage_dir)
