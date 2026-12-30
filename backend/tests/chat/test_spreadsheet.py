"""A file uploaded through the documents API reaches the statistics tool of the engine."""

import asyncio
import json
import uuid

import pytest

from app.modules.registry import load
from tests.ai.fake_claude import reply, routed, text, tool

from .test_chat import API, ask, new

if load("documents", "service") is None:
    pytest.skip("no documents module", allow_module_level=True)

CSV = b"group,y\na,1\na,2\na,3\nb,4\nb,5\nb,7\n"


async def upload(c) -> str:
    r = await c.post("/api/v1/documents", files={"file": ("scores.csv", CSV)})
    assert r.status_code == 201, r.text
    doc = r.json()["id"]
    for _ in range(60):
        r = (await c.get(f"/api/v1/documents/{doc}")).json()
        if r["status"] != "processing":
            break
        await asyncio.sleep(0.5)
    assert r["status"] == "ready", r
    return doc


async def test_statistics_on_an_uploaded_spreadsheet(claude, make_client, tmp_path, monkeypatch):
    from app.modules.documents.config import research_settings
    from app.modules.documents.storage import storage

    monkeypatch.setattr(research_settings(), "storage_dir", str(tmp_path))
    storage.cache_clear()
    try:
        c, stranger = await make_client(), await make_client()
        doc, cid = await upload(c), await new(c)
        test = tool(
            "run_statistical_test",
            {"test": "t_independent", "params": {"outcome": "y", "group": "group"}, "path": "scores.csv"},
        )
        claude.script = [routed("05-statistical-analysis"), reply(test), reply(text("Done."))]
        done = (await ask(c, cid, "Do the groups differ?", document_ids=[doc], document_consent=True))[1]
        assert [(t["name"], t["status"]) for t in done["tools"]] == [("run_statistical_test", "completed")], done
        assert done["error"] is None and done["demo"] is False
        result = json.dumps(claude.requests[-1]["messages"][-1], default=str)
        assert "Welch" in result or "p_value" in result, result
        # Someone else can neither attach it nor learn that it exists.
        other = await new(stranger)
        for doc_id in (doc, str(uuid.uuid4())):
            r = await stranger.post(
                f"{API}/{other}/messages", json={"content": "x", "document_ids": [doc_id], "document_consent": True}
            )
            assert r.status_code == 404
    finally:
        storage.cache_clear()
