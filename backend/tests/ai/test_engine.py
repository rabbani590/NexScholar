import httpx2
import pytest

from app.modules.ai import batch, orchestrator
from app.modules.ai.engine import EngineSession, safe_name, tool_specs
from app.modules.ai.routing import Route
from app.modules.skills import catalog
from app.modules.usage.service import month_summary


@pytest.mark.parametrize("skill", [s.id for s in catalog.skills()])
def test_every_skill_reaches_the_prompt(skill):
    turn = orchestrator.Turn(user_id=None, text="x", online=False)
    brief = orchestrator._brief(Route(skills=[skill], disciplines=["social-sciences"]), turn)
    assert catalog.all_skills()[skill].instructions in brief and "turned off look-ups" in brief


def test_prompt_start_is_the_same_for_everyone():
    assert "Never" in orchestrator.system_prompt() and "UNVERIFIED" in orchestrator.system_prompt()


async def test_the_workspace_is_closed(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("SECRET_KEY", "s")
    async with EngineSession(online=False) as e:
        assert (
            not {"ANTHROPIC_API_KEY", "SECRET_KEY", "DATABASE_URL"} & set(e._env())
            and e._env()["PHDRI_OFFLINE"] == "1"
        )
        await e.start()
        assert len(tool_specs()) >= 40
        for name, args in (
            ("read_workspace_file", {"path": "../../etc/passwd"}),
            ("read_workspace_file", {"path": "/etc/passwd"}),
            ("write_workspace_file", {"path": "../x.md", "content": ""}),
            ("write_workspace_file", {"path": "x.sh", "content": ""}),
            ("read_engine_file", {"path": "../backend/app/config.py"}),
            ("read_engine_file", {"path": "scripts/phd.py"}),
            ("analyse_research_dataset", {"path": "/etc/passwd"}),
            ("run_research_command", {"args": ["data", "profile", "/etc/passwd"]}),
            ("run_research_command", {"args": ["repro", "run", "x"]}),
            ("run_research_command", {"args": ["--", "repro", "run", "x"]}),
            ("run_research_command", {"args": ["stats", "model", "--r-c"]}),
            ("run_research_command", {"args": ["evidence", "judge", "x"]}),
            ("run_statistical_test", {"test": "not-a-test", "params": {}}),
        ):
            text, ok = await e.call(name, args)
            assert not ok and "root:" not in text, (name, args, text)
        text, ok = await e.call("run_research_command", {"args": ["discipline", "list"]})
        assert ok and "medical-health" in text
        assert "offline" in (await e.call("search_academic_papers", {"query": "sleep"}))[0].lower()
        root = e.root
    assert not root.exists()


@pytest.mark.parametrize(
    "raw,safe",
    [
        ("../../a.pdf", "a.pdf"),
        ("C:\\x\\b c.csv", "b c.csv"),
        (".env", "env"),
        ("a;rm -rf.csv", "a_rm -rf.csv"),
        ("", "file"),
    ],
)
def test_safe_name(raw, safe):
    assert safe_name(raw) == safe


async def test_batch_is_half_price(claude, make_client, session):
    user = (await make_client()).user
    done = False
    usage = {"input_tokens": 1000, "output_tokens": 1000}
    msg = {
        "id": "m",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "content": [{"type": "text", "text": "A"}],
        "usage": usage,
    }

    async def handle(request: httpx2.Request) -> httpx2.Response:
        import json

        if request.url.path.endswith("/results"):
            rows = [
                {"custom_id": "a", "result": {"type": "succeeded", "message": msg}},
                {"custom_id": "b", "result": {"type": "expired"}},
            ]
            return httpx2.Response(
                200,
                content="\n".join(map(json.dumps, rows)).encode(),
                headers={"content-type": "application/x-jsonl"},
            )
        return httpx2.Response(
            200,
            json={
                "id": "batch_1",
                "type": "message_batch",
                "processing_status": "ended" if done else "in_progress",
                "results_url": "https://api.anthropic.com/v1/messages/batches/batch_1/results",
                "request_counts": {
                    "processing": 0,
                    "succeeded": 1,
                    "errored": 0,
                    "canceled": 0,
                    "expired": 1,
                },
                "created_at": "2026-12-30T00:00:00Z",
                "expires_at": "2026-12-31T00:00:00Z",
            },
        )

    claude._handle = handle
    import anthropic

    claude.client = anthropic.AsyncAnthropic(
        api_key="k", http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handle))
    )
    bid, records = await batch.submit(
        [batch.BatchItem(k, [{"role": "user", "content": "x"}]) for k in "ab"], user_id=user.id
    )
    assert (await month_summary(session, user.id))["held_usd"] > 0
    assert await batch.collect(bid, records) is None
    done = True
    out = await batch.collect(bid, records)
    assert out == {
        "a": {"ok": True, "text": "A", "stop_reason": "end_turn"},
        "b": {"ok": False, "error": "expired"},
    }
    m = await month_summary(session, user.id)
    assert (m["spent_usd"], m["held_usd"], m["failed"]) == (0.012, 0, 1)
