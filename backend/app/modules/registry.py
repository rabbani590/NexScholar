"""Finds the feature modules that are present, for routers and for table metadata."""

import importlib
import importlib.util
from types import ModuleType

MODULES = (
    "auth", "projects", "thesis", "supervisor",
    "ai", "skills", "chat", "usage",
    "documents", "literature", "statistics", "reports",
    "billing", "institutions", "admin",
    "features", "jobs", "corpus", "graph", "gaps", "agents", "copilot",
    "planner", "teams", "journals", "proposals", "viva", "reprolab", "evidence",
    "health",
    "alerts",
)


def load(module: str, part: str) -> ModuleType | None:
    """Import app.modules.<module>.<part>, or return None when it does not exist.

    An existing file that fails to import raises: a broken module must not vanish quietly.
    """
    if importlib.util.find_spec(f"app.modules.{module}") is None:
        return None
    name = f"app.modules.{module}.{part}"
    return importlib.import_module(name) if importlib.util.find_spec(name) else None


def import_all_models() -> None:
    import app.models  # noqa: F401

    for module in MODULES:
        load(module, "models")
