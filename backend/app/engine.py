"""Access to the shared research engine (engine/scripts/phdri), the same code the Claude plugin runs."""

import importlib
import sys
from pathlib import Path
from types import ModuleType

from app.config import settings
from app.errors import AppError, NotConfigured


def engine_module(name: str) -> ModuleType:
    """engine_module("thesis") -> phdri.thesis"""
    scripts = Path(settings.engine_path) / "scripts"
    if not (scripts / "phdri").is_dir():
        raise NotConfigured("The research engine")
    for path in (str(scripts), str(settings.engine_path)):
        if path not in sys.path:
            sys.path.append(path)
    return importlib.import_module(f"phdri.{name}")


def run_engine(fn, *args, **kwargs):
    """Call an engine function and turn its expected failures into API errors."""
    error = engine_module("common").PhdriError
    try:
        return fn(*args, **kwargs)
    except error as exc:
        raise AppError(422, f"engine_{exc.code}", exc.message, {"hint": exc.hint} if exc.hint else None) from exc
