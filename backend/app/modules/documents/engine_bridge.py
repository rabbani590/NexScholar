"""Import the shared research engine in this process. Used only for lookups and text work, never to open user files."""

from __future__ import annotations

import os
import sys
from functools import lru_cache

from app.config import settings

from .config import research_settings
from .errors import from_engine


@lru_cache
def load_engine() -> None:
    root = research_settings().engine_path()
    for p in (str(root), str(root / "scripts")):
        if p not in sys.path:
            sys.path.append(p)
    for name, value in {
        "PHDRI_CACHE_DIR": research_settings().literature_cache_dir,
        "PHDRI_CONTACT_EMAIL": settings.contact_email,
        "OPENALEX_API_KEY": settings.openalex_api_key,
        "SEMANTIC_SCHOLAR_API_KEY": settings.semantic_scholar_api_key,
        "NCBI_API_KEY": settings.ncbi_api_key,
    }.items():
        if value:
            os.environ.setdefault(name, value)


def call(fn, *args, **kwargs):
    """Call an engine function and turn its expected failures into API errors."""
    load_engine()
    from phdri.common import PhdriError, clean

    try:
        return clean(fn(*args, **kwargs))
    except PhdriError as exc:
        raise from_engine(exc.as_dict()) from exc
