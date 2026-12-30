"""Settings of the research modules that core does not hold, read from the environment. Core's own settings are used where they exist."""  # noqa: E501

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import settings


class ResearchSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    storage_dir: str = settings.local_storage_dir  # used only when S3_BUCKET is empty
    s3_kms_key_id: str = ""
    max_unzipped_mb: int = 300
    storage_quota_mb: int = 5120  # per user
    sandbox_timeout_s: int = 180
    sandbox_ocr_timeout_s: int = 780  # below the limit for one Celery task
    sandbox_memory_mb: int = 4096
    sandbox_parallel: int = 2  # engine processes at the same time, per API or worker process
    documents_use_celery: bool = False  # false: documents are read in the API process's background tasks
    literature_cache_dir: str = ""  # caches public metadata for seven days when set

    @property
    def max_upload_bytes(self) -> int:
        return settings.max_upload_mb * 1024**2

    def engine_path(self) -> Path:
        for p in (Path(settings.engine_path), *(x / "engine" for x in Path(__file__).resolve().parents)):
            if (p / "scripts" / "phdri").is_dir():
                return p.resolve()
        raise RuntimeError("The research engine was not found. Set ENGINE_PATH.")


@lru_cache
def research_settings() -> ResearchSettings:
    return ResearchSettings()
