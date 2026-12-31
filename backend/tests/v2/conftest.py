import pytest

from app.modules.documents.config import research_settings
from app.modules.documents.storage import storage
from tests.ai.fixtures import claude  # noqa: F401


@pytest.fixture(autouse=True)
def stored(tmp_path, monkeypatch):
    monkeypatch.setattr(research_settings(), "storage_dir", str(tmp_path / "store"))
    storage.cache_clear()
    yield
    storage.cache_clear()
