import pytest

from app.modules.documents.config import research_settings
from app.modules.documents.storage import storage


@pytest.fixture(autouse=True)
def stored(tmp_path, monkeypatch):
    """Files of a test go to its own folder. Returns a function that lists them."""
    monkeypatch.setattr(research_settings(), "storage_dir", str(tmp_path / "store"))
    storage.cache_clear()
    yield lambda: [p for p in (tmp_path / "store").rglob("*") if p.is_file()]
    storage.cache_clear()
