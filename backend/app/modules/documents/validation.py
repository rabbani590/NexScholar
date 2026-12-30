"""Checks on an uploaded file before any parser opens it. The extension, the content and the container must agree."""  # noqa: E501

from __future__ import annotations

import io
import re
import unicodedata
import zipfile

from .config import research_settings
from .errors import ResearchError

OFFICE = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml", ".pptx": "ppt/presentation.xml"}
TEXT = {".csv", ".txt"}
IMAGES = {
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".tif": b"",
    ".tiff": b"",
}
ALLOWED = {".pdf", *OFFICE, *TEXT, *IMAGES}
DATASETS = {".csv", ".xlsx"}
MEDIA = {
    ".pdf": "application/pdf",
    ".csv": "text/csv; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


def safe_name(name: str | None) -> str:
    """A display name without folders, control characters or tricks with the reading direction."""
    name = unicodedata.normalize("NFC", (name or "").replace("\\", "/").rsplit("/", 1)[-1])
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C")
    name = re.sub(r"\s+", " ", re.sub(r'[<>:"|?*]', "_", name)).strip(" .")
    if not name:
        raise ResearchError("invalid_input", "The file has no name.")
    stem, dot, ext = name.rpartition(".")
    return f"{stem[:200]}.{ext[:10]}" if dot else name[:200]


def _office(data: bytes, ext: str) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            items = z.infolist()
            names = {i.filename for i in items}
            if (
                len(items) > 20_000
                or sum(i.file_size for i in items) > research_settings().max_unzipped_mb * 1024**2
            ):
                raise ResearchError("file_too_large", "The file expands to more than this service accepts.")
            if any(i.flag_bits & 1 for i in items):
                raise ResearchError(
                    "password_protected", "The file needs a password. Save an unprotected copy."
                )
    except zipfile.BadZipFile as exc:
        raise ResearchError(
            "corrupt_file",
            "This is not a valid Office file. It may need a password, or be an old .doc or .xls file.",
        ) from exc
    if OFFICE[ext] not in names:
        raise ResearchError("type_mismatch", f"The content of the file is not {ext[1:].upper()}.")
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        raise ResearchError(
            "macros_not_allowed", "Files with macros are not accepted. Save the file without macros."
        )


def check(name: str | None, data: bytes) -> tuple[str, str]:
    """Return the safe file name and its extension, or refuse the file with a reason."""
    name = safe_name(name)
    ext = "." + name.rpartition(".")[2].lower() if "." in name else ""
    if ext not in ALLOWED:
        raise ResearchError(
            "unsupported_type", f"'{ext or name}' files are not supported.", {"supported": sorted(ALLOWED)}
        )
    if not data:
        raise ResearchError("empty_file", "The file is empty.")
    if ext == ".pdf" and b"%PDF" not in data[:1024]:
        raise ResearchError("type_mismatch", "This is not a real PDF. It may be a web page saved as .pdf.")
    if ext in OFFICE:
        _office(data, ext)
    if ext in IMAGES:
        good = (
            data[:4] in (b"II*\x00", b"MM\x00*") if ext in (".tif", ".tiff") else data.startswith(IMAGES[ext])
        )
        if not good:
            raise ResearchError("type_mismatch", f"The content of the file is not {ext[1:].upper()}.")
    if ext in TEXT and data[:2] not in (b"\xff\xfe", b"\xfe\xff") and b"\x00" in data[:8192]:
        raise ResearchError("type_mismatch", "This is a binary file, not text.")
    return name, ext
