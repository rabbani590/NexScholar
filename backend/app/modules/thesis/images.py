"""Pictures in chapters: checked, stripped of metadata and stored with the project."""

import io
import re
import uuid
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError
from app.modules.thesis.models import ThesisImage

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_SIDE = 3000
MAX_PER_PROJECT = 200
FORMATS = ("PNG", "JPEG", "WEBP", "GIF", "TIFF")


def path_of(project_id: uuid.UUID, image_id: uuid.UUID) -> str:
    return f"{settings.api_prefix}/projects/{project_id}/images/{image_id}"


def clean(raw: bytes) -> tuple[bytes, str, int, int]:
    """Decode and write the picture again, which drops location data and anything hidden in the file."""
    if len(raw) > MAX_BYTES:
        raise AppError(413, "too_large", "Pictures can be up to 10 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=FORMATS) as opened:
                if opened.width * opened.height > MAX_PIXELS:
                    raise AppError(413, "too_large", "This picture has too many pixels.")
                photo = opened.format == "JPEG"
                image = ImageOps.exif_transpose(opened).convert("RGB" if photo else "RGBA")
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as exc:
        raise AppError(422, "not_an_image", "Use a PNG, JPEG, WebP, GIF or TIFF picture.") from exc
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    image.info.clear()
    out = io.BytesIO()
    if photo:
        image.save(out, "JPEG", quality=90)
    else:
        image.save(out, "PNG", optimize=True)
    return out.getvalue(), "image/jpeg" if photo else "image/png", image.width, image.height


async def load_used(session: AsyncSession, project_id: uuid.UUID, texts: list[str]) -> dict[str, bytes]:
    """Pictures of this project that the texts link to, by link. Other addresses are never fetched."""
    prefix = re.escape(f"{settings.api_prefix}/projects/{project_id}/images/")
    link = re.compile(prefix + r"([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})")
    ids = {uuid.UUID(m) for t in texts for m in link.findall(t)}
    if not ids:
        return {}
    rows = await session.execute(select(ThesisImage.id, ThesisImage.data).where(
        ThesisImage.project_id == project_id, ThesisImage.id.in_(ids)))
    return {path_of(project_id, i): data for i, data in rows}
