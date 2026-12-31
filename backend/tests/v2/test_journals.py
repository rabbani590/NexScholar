"""Journal Finder. The services answer from a fake transport in their documented shape; no live service is contacted."""

import json

import pytest

from app.modules.projects.models import Reference
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project
from tests.literature.test_literature import net  # noqa: F401

V = "/api/v1/journal-searches"
ABSTRACT = ("Remote work changes how nurses recover from strain. We surveyed hospital nurses in two countries and measured burnout, sleep and "
            "workload over six months. Remote rounds reduced burnout where staffing was adequate.")
BODY = {"title": "Remote rounds and burnout of nurses", "abstract": ABSTRACT, "keywords": ["burnout", "nursing"], "query": "nurse burnout remote"}


def source(n, name, topics, **kw):
    return {"id": f"https://openalex.org/S{n}", "display_name": name, "issn_l": ("0028-0836", "1932-6203")[n - 1], "issn": [("0028-0836", "1932-6203")[n - 1]],
            "host_organization_name": "Press", "homepage_url": "https://journal.example.org", "works_count": 900, "is_oa": n == 2, "is_in_doaj": n == 2,
            "apc_usd": 1500 if n == 2 else None, "last_publication_year": 2026, "topics": [{"display_name": t} for t in topics], **kw}


@pytest.fixture
def services(net):  # noqa: F811
    net.on("api.openalex.org/works", {"meta": {"count": 3}, "results": [{"title": "Burnout of nurses", "publication_year": 2024, "doi": "https://doi.org/10.1/a", "primary_location": {"source": {"id": "https://openalex.org/S1"}}}],
                                      "group_by": [{"key": "https://openalex.org/S1", "key_display_name": "Nursing Letters", "count": 9}, {"key": "https://openalex.org/S2", "key_display_name": "Steel", "count": 1}, {"key": "unknown", "count": 4}]})
    net.on("api.openalex.org/sources/S1", source(1, "Nursing Letters", ["Nurse burnout and workload", "Hospital staffing", "Sleep and recovery"]))
    net.on("api.openalex.org/sources/S2", source(2, "Steel", ["Steel structures", "Concrete fatigue behaviour"]))
    net.on("api.crossref.org/journals", {"message": {"title": "Nursing Letters", "publisher": "Press", "ISSN": ["0028-0836"], "counts": {"total-dois": 900}}})
    net.on("doaj.org/api/search/journals", {"total": 0, "results": []})
    net.on("doaj.org/api/search/journals/issn:1932-6203", {"total": 1, "results": [{"id": "abc", "bibjson": {
        "keywords": ["steel"], "subject": [{"term": "Engineering"}], "apc": {"has_apc": True, "max": [{"price": 1400, "currency": "EUR"}], "url": "https://journal.example.org/fees"},
        "ref": {"aims_scope": "https://journal.example.org/scope", "author_instructions": "javascript:alert(1)"}, "editorial": {"review_process": ["Double anonymous peer review"]},
        "preservation": {"has_preservation": True}, "publication_time_weeks": 12}}]})
    return net


async def find(c, **kw):
    r = await c.post(V, json={**BODY, **kw})
    assert r.status_code == 202, r.text
    return (await c.get(f"{V}/{r.json()['id']}")).json()


async def test_every_fact_has_its_source_and_the_abstract_stays_here(make_client, services):
    c = await make_client()
    x = await find(c)
    assert x["job"]["status"] == "done", x["job"]
    first, second = x["journals"]
    assert first["name"] == "Nursing Letters" and first["overlap"] > (second["overlap"] or 0) and "burnout" in first["shared_terms"]
    assert first["similar"][0]["title"] == "Burnout of nurses"
    for j in x["journals"]:
        assert all(f["source"] and f["url"].startswith("https://") and f["retrieved_at"] for f in j["facts"])
    facts = {f["id"]: f["value"] for f in second["facts"]}
    assert facts["apc_doaj"] == ["1400 EUR"] and facts["doaj"] == "Listed" and "guidelines" not in facts  # an unsafe link is dropped
    assert "doaj" not in {f["id"] for f in first["facts"]}  # not found is not written as a fact
    assert first["warnings"][0]["kind"] == "retractions"
    assert first["assessment"]["verdict"] == "insufficient_evidence"
    assert {k["check"] for k in second["assessment"]["in_favour"]} >= {"doaj_listed", "peer_review_described", "archive_policy", "fees_transparent"}
    sent = json.dumps(services.calls)
    assert "nurse burnout remote" in sent and "six months" not in sent and BODY["title"] not in sent and c.user.email not in sent
    text_ = json.dumps(x).lower()
    assert "impact factor" in x["note"].lower() and '"impact_factor"' not in text_


async def test_the_researcher_checks_and_decides(make_client, services):
    c = await make_client()
    x = await find(c)
    url, j = f"{V}/{x['id']}", x["journals"][0]
    one = f"{url}/journals/{j['id']}"
    assert (await c.put(f"{one}/checks/editors_verified", json={"answer": "no"})).json()["error"]["code"] == "source_required"
    for k in ("editors_verified", "metrics_genuine"):
        r = await c.put(f"{one}/checks/{k}", json={"answer": "no", "source": "https://uni.example.org/staff", "checked_on": "2026-12-01"})
        assert r.status_code == 200, r.text
    assert r.json()["assessment"]["verdict"] == "serious_concerns"
    assert (await c.put(f"{one}/checks/nonsense", json={"answer": "yes", "source": "https://a.org"})).status_code == 404
    await c.patch(one, json={"status": "shortlisted", "note": "Ask my supervisor", "scope": "We publish research on nurse burnout, sleep, workload and staffing."})
    again = await c.post(f"{url}/run", json={"limit": 5})
    assert again.status_code == 202
    after = (await c.get(url)).json()["journals"]
    assert len(after) == 2  # decided journals are kept, the others are read again without doubles
    kept = next(r for r in after if r["id"] == j["id"])
    assert kept["note"] == "Ask my supervisor" and kept["scope_origin"] == "researcher" and len(kept["checks"]) == 2
    md = (await c.get(f"{url}/report", params={"format": "md", "shortlist": True})).text
    assert "Nursing Letters" in md and "Steel" not in md and "OpenAlex: https://" in md
    assert (await c.get(f"{url}/report", params={"format": "docx"})).content[:2] == b"PK"


async def test_add_by_issn_and_from_the_references(make_client, services, session):
    c = await make_client()
    p = await project(session, c.user)
    session.add_all([Reference(project_id=p.id, title=f"T{n}", venue="Steel", ref_type="article") for n in range(3)])
    await session.commit()
    services.on("api.openalex.org/sources", {"results": [source(2, "Steel", ["Steel structures", "Concrete fatigue behaviour"])]})
    services.on("api.openalex.org/sources/S1", source(1, "Nursing Letters", ["Nurse burnout and workload", "Hospital staffing"]))
    x = await find(c, project_id=str(p.id))
    steel = next(j for j in x["journals"] if j["name"] == "Steel")
    assert steel["origin"] == "references" and steel["cited_here"] == 3
    url = f"{V}/{x['id']}/journals"
    assert (await c.post(url, json={"issn": "0028-0837"})).json()["error"]["code"] == "bad_issn"
    services.on("api.openalex.org/sources/issn:0028-0836", source(1, "Nursing Letters", ["Nurse burnout"]))
    assert (await c.post(url, json={"issn": "0028-0836"})).status_code == 409


async def test_ai_fit_needs_consent_and_a_silent_service_is_an_error(make_client, services, claude):
    c = await make_client()
    assert (await c.post(V, json={**BODY, "ai": True})).json()["error"]["code"] == "consent_required"
    claude.script = [reply(text(json.dumps({"journals": [{"number": 1, "for": ["Same topic"], "against": []}, {"number": 9, "for": [], "against": []}]})))]
    x = await find(c, ai=True, ai_consent=True)
    assert x["journals"][0]["ai_fit"]["for"] == ["Same topic"]
    services.routes.clear()
    x = await find(c)
    assert x["job"]["status"] == "failed" and x["journals"] == [] and x["job"]["error"]["code"] == "network_error"
    assert (await c.post(V, json={**BODY, "title": "abc", "abstract": "Too short an abstract to say anything useful."})).status_code == 422


async def test_private_to_its_owner(make_client, services):
    c, other = await make_client(), await make_client()
    x = await find(c)
    url = f"{V}/{x['id']}"
    assert (await other.get(url)).status_code == 404 and (await other.get(V)).json()["total"] == 0
    assert (await other.patch(f"{url}/journals/{x['journals'][0]['id']}", json={"note": "x"})).status_code == 404
    assert (await other.delete(url)).status_code == 404 and (await c.delete(url)).status_code == 204
