from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import email
from app.config import settings
from app.modules.alerts import service
from app.modules.alerts.models import Alert, Watch
from app.modules.billing import service as billing
from app.modules.literature.models import SavedPaper
from app.modules.projects.models import Reference
from tests.documents.samples import project
from tests.literature.test_literature import CR, OA, net  # noqa: F401

from .samples import FIELDS

URL = "/api/v1/alerts"


def work(n: int, title: str, **kw) -> dict:
    return {**OA, "id": f"https://openalex.org/W{n}", "title": title, "doi": f"https://doi.org/10.5555/{n}", "publication_date": "2026-12-01", **kw}


async def watch(c, **kw) -> dict:
    r = await c.post(f"{URL}/watches", json=kw)
    assert r.status_code == 201, r.text
    return r.json()


async def again(session, wid, **ago):
    """Let the last check lie further back."""
    w = await session.get(Watch, wid, populate_existing=True)
    w.checked_at = datetime.now(UTC) - timedelta(**(ago or {"days": 7}))
    w.next_check_at = datetime.now(UTC) - timedelta(minutes=1)
    await session.commit()


@pytest.mark.parametrize("field", list(FIELDS))
async def test_new_papers_on_a_topic_of_every_discipline(field, make_client, session, net):  # noqa: F811
    topic, *_, outcome = FIELDS[field]
    c = await make_client()
    p = await project(session, c.user)
    session.add(Reference(project_id=p.id, title="Known", doi="10.5555/2"))
    await session.commit()
    net.on("openalex.org/works", {"meta": {"count": 2}, "results": [work(1, f"{topic} and {outcome}"), work(2, "Known already")]})
    w = await watch(c, kind="topic", query=f"{topic} {outcome}", project_id=str(p.id), wants=["paper"])
    r = (await c.post(f"{URL}/watches/{w['id']}/check")).json()
    assert r["new"] == 1 and r["watch"]["state"]["paper_matches"] == 2 and r["watch"]["checked_at"]
    x = (await c.get(URL)).json()
    a = x["items"][0]
    assert (a["kind"], a["title"], a["source_url"], a["source_name"]) == ("paper", f"{topic} and {outcome}", "https://openalex.org/W1", "OpenAlex")
    assert a["retrieved_at"] and x["unread"] == {"paper": 1} and a["watch_name"] == f"{topic} {outcome}"
    sent = net.calls[-1]
    assert sent["params"]["search"] == f"{topic} {outcome}" and str(date.today() - timedelta(days=30)) in sent["params"]["filter"]
    assert c.user.email not in str(net.calls) and str(p.id) not in str(net.calls)
    # The record can go straight into the library.
    assert (await c.post("/api/v1/literature/papers", json={"project_id": str(p.id), "papers": [a["paper"]]})).status_code == 201


async def test_the_same_news_comes_once(make_client, session, net):  # noqa: F811
    c = await make_client()
    net.on("openalex.org/works", {"meta": {"count": 1}, "results": [work(1, "First")]})
    w = await watch(c, kind="topic", query="sleep memory", wants=["paper", "dataset"])
    assert (await c.post(f"{URL}/watches/{w['id']}/check")).json()["new"] == 2  # as a paper and as a dataset: the fake answers both alike
    assert (await c.post(f"{URL}/watches/{w['id']}/check")).json()["error"]["code"] == "checked_recently"
    await again(session, w["id"])
    net.on("openalex.org/works", {"meta": {"count": 2}, "results": [work(1, "First"), work(3, "Second")]})
    assert (await c.post(f"{URL}/watches/{w['id']}/check")).json()["new"] == 2
    assert (await c.post(f"{URL}/read", json={"all": True})).json()["marked"] == 4
    assert (await c.get(f"{URL}?unread=true")).json()["total"] == 0 and (await c.get(f"{URL}?kind=dataset")).json()["total"] == 2


async def test_corrections_and_retractions_reach_the_library(make_client, session, net):  # noqa: F811
    c = await make_client()
    p = await project(session, c.user)
    ref, paper = Reference(project_id=p.id, title="Attention", doi="10.1000/ABC"), SavedPaper(owner_id=c.user.id, project_id=p.id, title="Fine", authors=[], doi="10.1000/ok", source="manual", retrieved_at=datetime.now(UTC), record={})
    session.add_all([ref, paper])
    await session.commit()
    notice = {"updated-by": [{"type": "correction", "DOI": "10.1000/c1", "updated": {"date-parts": [[2026, 3, 1]]}}, {"type": "retraction", "DOI": "10.1000/r1", "updated": {"date-parts": [[2026, 5, 2]]}}]}
    net.on("crossref.org/works", {"message": {"items": [{**CR, **notice}, {**CR, "DOI": "10.1000/ok"}]}})
    net.on("openalex.org/works", {"results": [{**OA, "is_retracted": True}]})
    w = await watch(c, kind="references", project_id=str(p.id))
    r = (await c.post(f"{URL}/watches/{w['id']}/check")).json()
    assert r["new"] == 2 and r["watch"]["state"] == {"dois": 2, "found": 2, "left_out": 0, "new": 2}
    by = {a["kind"]: a for a in (await c.get(URL)).json()["items"]}
    assert set(by) == {"correction", "retraction"}
    assert by["retraction"]["source_url"] == "https://doi.org/10.1000/r1" and "2026-05-02" in by["retraction"]["detail"] and by["retraction"]["title"] == "Attention"
    await session.refresh(ref)
    await session.refresh(paper)
    assert ref.verification_status == "retracted" and paper.doi_status != "retracted"


async def test_new_citations_of_a_paper(make_client, net):  # noqa: F811
    c = await make_client()
    net.on("openalex.org/works", {"meta": {"count": 1}, "results": [work(9, "A later study")]})
    net.on("openalex.org/works/https://doi.org/", OA)
    net.on("crossref.org/works", {"message": {"items": [CR]}})
    assert (await c.post(f"{URL}/watches", json={"kind": "paper", "doi": "hello"})).status_code == 422
    w = await watch(c, kind="paper", doi="https://doi.org/10.1000/ABC")
    assert w["name"] == "10.1000/abc" and w["wants"] == ["citation", "notice"]
    r = (await c.post(f"{URL}/watches/{w['id']}/check")).json()
    assert r["new"] == 1 and r["watch"]["name"] == "Attention and memory" and r["watch"]["state"]["cited_by"] == 5
    assert any("cites:W1," in str(x["params"].get("filter")) for x in net.calls)


async def test_emerging_topics_need_a_growing_share(make_client, net, monkeypatch):  # noqa: F811
    c = await make_client()
    replies = []

    def groups(total, **n):
        return {"meta": {"count": total}, "results": [], "group_by": [{"key": f"https://openalex.org/{k}", "key_display_name": k, "count": v} for k, v in n.items()]}

    real = net.get
    monkeypatch.setattr(net, "get", lambda url, params=None, headers=None, **kw: (net.on("openalex.org/works", replies.pop(0)), real(url, params, headers, **kw))[1])
    w = await watch(c, kind="topic", query="burnout", wants=["emerging"])
    # All works doubled. T1 only kept up with that, T2 grew far more, T3 is too small to tell.
    replies += [groups(400, T1=100, T2=90, T3=4), groups(200, T1=50, T2=10)]
    assert (await c.post(f"{URL}/watches/{w['id']}/check")).json()["new"] == 1
    a = (await c.get(URL)).json()["items"][0]
    assert a["title"] == "T2" and "90 of 400" in a["detail"] and "no proof" in a["detail"]


async def test_a_failing_service_is_reported_and_tried_later(make_client, session, net):  # noqa: F811
    c = await make_client()
    w = await watch(c, kind="topic", query="burnout", wants=["paper"])
    r = await c.post(f"{URL}/watches/{w['id']}/check")
    assert r.status_code == 502
    x = (await c.get(f"{URL}/watches")).json()["items"][0]
    assert "could not be reached" in x["problem"] and x["checked_at"] is None and datetime.fromisoformat(x["next_check_at"]) > datetime.now(UTC) + timedelta(hours=5)
    net.on("openalex.org/works", {"odd": 1})
    assert (await c.post(f"{URL}/watches/{w['id']}/check")).status_code == 502


async def test_the_hourly_run_and_its_email(make_client, session, net, monkeypatch):  # noqa: F811
    c, lapsed = await make_client(), await make_client()
    net.on("openalex.org/works", {"meta": {"count": 1}, "results": [work(1, "News")]})
    w, quiet, other = await watch(c, kind="topic", query="burnout", wants=["paper"]), await watch(c, kind="topic", query="sleep", wants=["paper"], email=False), await watch(lapsed, kind="topic", query="burnout", wants=["paper"])

    async def premium(s, uid):
        return uid != lapsed.user.id

    monkeypatch.setattr(billing, "has_premium", premium)
    monkeypatch.setattr(type(settings), "smtp_configured", property(lambda _: True))
    sent, answers = [], ["failed", "sent"]

    async def send(to, subject, body):
        sent.append((to, subject, body))
        return answers.pop(0)

    monkeypatch.setattr(email, "send", send)
    assert await service.run_due(session) == 2  # the account without a subscription is passed over
    assert "Premium" in (await session.get(Watch, other["id"], populate_existing=True)).problem
    assert sent[0][0] == c.user.email and sent[0][1] == "1 new research alert" and "https://openalex.org/W1" in sent[0][2] and "sleep" not in sent[0][2]
    assert await service.run_due(session) == 0 and len(sent) == 2  # the failed email was sent again, and nothing was due
    assert await service.run_due(session) == 0 and len(sent) == 2
    assert await session.scalar(select(func.count()).select_from(Alert)) == 2 and quiet["email"] is False
    monkeypatch.setattr(settings, "alert_checks_per_hour", 1)
    await again(session, w["id"])
    await again(session, quiet["id"])
    assert await service.run_due(session) == 1  # never more than the platform allows


async def test_limits_and_privacy(make_client, session, monkeypatch):
    c, stranger = await make_client(), await make_client()
    p = await project(session, c.user)
    w = await watch(c, kind="topic", query="burnout", project_id=str(p.id))
    assert (await c.post(f"{URL}/watches", json={"kind": "topic", "query": "Burnout ", "project_id": str(p.id)})).json()["error"]["code"] == "already_watching"
    assert (await c.post(f"{URL}/watches", json={"kind": "topic", "query": "burnout", "wants": ["citation"]})).status_code == 422
    assert (await stranger.post(f"{URL}/watches", json={"kind": "references", "project_id": str(p.id)})).status_code == 404
    for r in (await stranger.patch(f"{URL}/watches/{w['id']}", json={"active": False}), await stranger.delete(f"{URL}/watches/{w['id']}"), await stranger.post(f"{URL}/watches/{w['id']}/check")):
        assert r.status_code == 404
    assert (await stranger.get(f"{URL}/watches")).json()["total"] == 0
    assert (await c.patch(f"{URL}/watches/{w['id']}", json={"active": False, "frequency": "daily"})).json()["frequency"] == "daily"
    monkeypatch.setattr(settings, "alert_max_watches", 1)
    assert (await c.post(f"{URL}/watches", json={"kind": "topic", "query": "sleep"})).json()["error"]["code"] == "too_many_alerts"
    assert (await c.delete(f"{URL}/watches/{w['id']}")).status_code == 204
