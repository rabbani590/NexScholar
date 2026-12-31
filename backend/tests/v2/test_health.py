from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import Project
from app.modules.copilot.models import ThesisAlignment
from app.modules.health.service import AREAS, question_problems
from app.modules.literature.models import LiteratureSearch
from app.modules.planner.models import JourneyStage, ProjectTask
from app.modules.projects.models import Reference
from app.modules.thesis.models import Chapter
from tests.documents.samples import project

from .samples import FIELDS
from .test_supervision import join, supervise

API = "/api/v1"


async def scores(c, p):
    r = await c.get(f"{API}/projects/{p.id}/health")
    assert r.status_code == 200, r.text
    return {a["key"]: a for a in r.json()["areas"]}, r.json()


async def test_a_new_project_gets_no_bad_scores_for_what_is_not_there(make_client, session):
    c = await make_client()
    p = await project(session, c.user)
    a, body = await scores(c, p)
    assert list(a) == list(AREAS) and "advice" in body["note"]
    assert [k for k in a if a[k]["score"] is None] >= ["literature"]
    for k in ("literature", "evidence", "citations", "reproducibility", "progress"):
        assert a[k]["score"] is None, k
    assert a["questions"]["score"] is not None and a["questions"]["recommendations"]


async def test_scores_follow_from_the_records(make_client, session):
    c = await make_client()
    p = await project(session, c.user)
    p.questions, p.objectives, p.methodology = ["How does remote work relate to burnout among nurses in small hospitals?", "Better care"], ["Measure burnout"], "A survey of nurses. " * 20
    now = datetime.now(UTC)
    session.add_all([
        Reference(project_id=p.id, title="One", authors=[{"family": "A"}], year=now.year, venue="J", doi="10.1/a", verification_status="verified"),
        Reference(project_id=p.id, title="Two", authors=[], year=None, doi="10.1/b", verification_status="retracted"),
        LiteratureSearch(owner_id=c.user.id, project_id=p.id, query="burnout", sources=[{"source": "openalex", "status": "ok"}], returned=5),
        ThesisAlignment(project_id=p.id, position=0, kind="question", text="Q", places={"method": {"chapter": "M", "quote": "x"}, "result": None, "conclusion": None}),
        JourneyStage(project_id=p.id, key="a", title="Proposal", position=0, end_date=date.today() - timedelta(days=9), status="in_progress"),
        ProjectTask(project_id=p.id, title="Old", due_date=date.today() - timedelta(days=1), status="done"),
        Chapter(project_id=p.id, kind="introduction", title="Introduction", content="w " * 150, word_count=150), Chapter(project_id=p.id, kind="results", title="Results"),
    ])
    await session.commit()
    a, _ = await scores(c, p)
    by = lambda k: {x["text"]: x for x in a[k]["checks"]}  # noqa: E731
    assert by("questions")["Each question is one clear question"]["value"] == 0.5
    assert "Better" in by("questions")["Each question is one clear question"]["found"]
    assert by("citations")["References are complete"]["value"] == 0.5
    assert by("citations")["No reference is retracted or wrong"]["value"] == 0 and "retracted" in by("citations")["No reference is retracted or wrong"]["found"]
    assert by("literature")["More than one source was searched"]["value"] == 0.5
    assert by("methodology")["Each aim has a method"]["value"] == 1 and by("methodology")["Each aim has a result"]["value"] == 0
    assert by("progress")["The stages are on time"]["value"] == 0 and by("progress")["Tasks and milestones are done by their date"]["value"] == 1
    assert by("documentation")["Chapters are written down"]["value"] == 0.5
    for x in a.values():  # the score is the plain average of the checks that count
        vs = [k["value"] for k in x["checks"] if k["value"] is not None]
        assert x["score"] == (round(100 * sum(vs) / len(vs)) if vs else None)


async def test_history_export_and_access(make_client, session):
    c, sup, stranger = await make_client(), await make_client(role="supervisor"), await make_client()
    p = await project(session, c.user)
    url = f"{API}/projects/{p.id}/health"
    assert (await c.post(f"{url}/snapshots")).status_code == 201
    p.questions = ["How does remote work relate to burnout among nurses in small hospitals?"]
    await session.commit()
    second = (await c.post(f"{url}/snapshots")).json()
    h = (await c.get(url)).json()["history"]
    assert len(h) == 1 and h[0]["scores"] == second["scores"]
    assert (await stranger.get(url)).status_code == 404
    await supervise(c, p.id, sup)
    assert (await sup.get(url)).json()["access"] == "supervisor"
    assert (await sup.post(f"{url}/snapshots")).status_code in (403, 404)
    viewer = await make_client()
    await join(c, p.id, viewer, "viewer")
    assert (await viewer.get(url)).status_code == 200
    md = (await c.get(f"{url}/report?format=md")).text
    assert "Research question clarity" in md and "No score yet" in md
    assert (await c.get(f"{url}/report?format=docx")).content[:2] == b"PK"


@pytest.mark.parametrize("field", list(FIELDS))
async def test_questions_of_every_discipline_are_read_the_same_way(field, make_client, session):
    topic, _, _, place, outcome = FIELDS[field]
    q = f"How does {topic} relate to {outcome} in {place}?"
    assert question_problems(q) == []
    c = await make_client()
    p = await project(session, c.user)
    row = await session.scalar(select(Project).where(Project.id == p.id))
    row.questions = [q]
    await session.commit()
    a, _ = await scores(c, p)
    assert a["questions"]["checks"][1]["value"] == 1
    assert a["reproducibility"]["score"] is None


def test_wording_rules():
    assert question_problems("Burnout") == ["is not worded as a question", "is very short, so who, what or where may be missing"]
    assert question_problems("What is the role of sleep in the memory of adults? And of children?") == ["asks several questions at once"]
