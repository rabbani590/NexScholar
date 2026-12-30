"""Scholarly services are replaced by a fake transport with replies in their recorded shape. No live service is contacted."""  # noqa: E501

import json

import pytest
from documents import samples as s

from app.modules.documents.engine_bridge import load_engine

URL = "/api/v1/literature"
CR = {
    "DOI": "10.1000/ABC",
    "type": "journal-article",
    "title": ["Attention and <i>memory</i>"],
    "author": [{"family": "Smith", "given": "John"}],
    "issued": {"date-parts": [[2020, 1]]},
    "container-title": ["Memory Studies"],
    "volume": "12",
    "page": "1-9",
    "publisher": "P",
    "is-referenced-by-count": 4,
    "URL": "https://doi.org/10.1000/abc",
    "abstract": "<jats:p>We test memory.</jats:p>",
}
OA = {
    "id": "https://openalex.org/W1",
    "title": "Attention and memory",
    "type": "article",
    "publication_year": 2020,
    "doi": "https://doi.org/10.1000/abc",
    "authorships": [{"author": {"display_name": "Ludwig van Beethoven"}}],
    "abstract_inverted_index": {"Hello": [0], "world": [1]},
    "cited_by_count": 5,
    "biblio": {"first_page": "1", "last_page": "9"},
    "is_retracted": False,
    "open_access": {"oa_url": None},
}
PAPER = {
    "title": "Attention & memory",
    "authors": [{"family": "Smith", "given": "John"}],
    "year": 2020,
    "container": "Memory Studies",
    "volume": "12",
    "pages": "1-9",
    "doi": "10.1000/abc",
    "source": "crossref",
    "cited_by": 4,
}
BIB = "@article{a, title={A study of teams}, author={Doe, Jane and Roe, Rick}, year={2021}, journal={Work}, volume={3}, pages={1--5}, doi={10.1000/xyz}}"  # noqa: E501


@pytest.fixture
def net(monkeypatch):
    load_engine()
    import requests
    from integrations import http

    class Net:
        routes, calls = [], []

        def on(self, part, body, status=200):
            self.routes.insert(0, (part, body, status))

        def get(self, url, params=None, headers=None, **kw):
            self.calls.append({"url": url, "params": params or {}, "headers": headers or {}})
            for part, body, status in self.routes:
                if part in url:
                    r = requests.Response()
                    r.status_code, r._content = status, json.dumps(body).encode()
                    return r
            raise requests.exceptions.ConnectionError

    n = Net()
    n.routes, n.calls = [], []
    monkeypatch.setattr(http, "session", lambda: n)
    monkeypatch.setattr(http.time, "sleep", lambda *_: None)
    return n


async def test_search_shows_source_and_date_and_is_logged(make_client, session, net):
    net.on("api.openalex.org/works", {"results": [OA]})
    c = await make_client()
    p = await s.project(session, c.user)
    r = await c.get(f"{URL}/search", params={"q": "attention memory", "project_id": str(p.id)})
    x = r.json()["items"][0]
    assert (
        x["doi"] == "10.1000/abc"
        and x["abstract"] == "Hello world"
        and x["source_name"] == "OpenAlex"
        and x["retrieved_at"]
    )
    log = (await c.get(f"{URL}/searches", params={"project_id": str(p.id)})).json()["items"][0]
    assert log["query"] == "attention memory" and log["sources"] == [
        {"source": "openalex", "status": "ok", "hits_returned": 1}
    ]
    assert c.user.email not in json.dumps(net.calls)
    assert (
        await c.get(f"{URL}/search", params={"q": "abc", "source": "zotero"})
    ).status_code == 422  # never the server's own library


async def test_unreachable_services_are_an_error_not_an_empty_result(make_client, net):
    c = await make_client()
    r = await c.get(f"{URL}/search", params={"q": "attention"})
    assert r.status_code == 502 and r.json()["error"]["code"] == "network_error"


async def test_doi_states(make_client, net):
    c = await make_client()

    async def state(**kw):
        return (await c.post(f"{URL}/verify-doi", json={"doi": "10.1000/abc", **kw})).json()["status"]

    assert await state(title="Attention and memory") == "unverified"  # service down
    net.on("api.crossref.org/works", {"message": CR})
    assert await state(title="Attention and memory", year=2020, first_author="Smith") == "verified"
    assert await state(title="Deep sea fish of Norway") == "mismatch"
    assert await state() == "resolved"
    net.on("api.crossref.org/works", {}, 404)
    net.on("doi.org/doiRA", [{"DOI": "10.1000/abc", "status": "DOI does not exist"}])
    assert await state(title="Attention and memory") == "not_found"


async def test_metadata_trends_and_zotero(make_client, net):
    c = await make_client()
    net.on("api.crossref.org/works", {"message": CR})
    assert (await c.get(f"{URL}/metadata", params={"identifier": "https://doi.org/10.1000/ABC"})).json()[
        "abstract"
    ] == "We test memory."
    net.on(
        "api.openalex.org/works",
        {"meta": {"count": 30}, "group_by": [{"key": "2020", "count": 10}, {"key": "2022", "count": 20}]},
    )
    r = (await c.get(f"{URL}/trends", params={"q": "burnout", "from_year": 2020, "to_year": 2022})).json()
    assert r["per_year"] == [
        {"year": 2020, "count": 10},
        {"year": 2021, "count": 0},
        {"year": 2022, "count": 20},
    ]
    net.on("api.zotero.org", [{"data": {"key": "K", "itemType": "book", "title": "My book", "creators": []}}])
    r = await c.post(f"{URL}/zotero", json={"library": "users/12", "api_key": "sekret"})
    assert (
        r.json()["items"][0]["title"] == "My book"
        and net.calls[-1]["headers"]["Zotero-API-Key"] == "sekret"
        and "sekret" not in r.text
    )
    assert (await c.post(f"{URL}/zotero", json={"library": "../x", "api_key": "k"})).status_code == 422


async def test_collection_and_doi_result_on_paper(make_client, session, net):
    c = await make_client()
    p = await s.project(session, c.user)
    r = (await c.post(f"{URL}/papers", json={"project_id": str(p.id), "papers": [PAPER, PAPER]})).json()
    assert r["total"] == 1 and r["skipped_duplicates"] == 1
    i = r["items"][0]["id"]
    net.on("api.crossref.org/works", {"message": CR})
    await c.post(f"{URL}/verify-doi", json={"doi": "10.1000/abc", "paper_id": i})
    assert (await c.get(f"{URL}/papers/{i}")).json()["doi_status"] == "verified"
    r = await c.patch(f"{URL}/papers/{i}", json={"tags": ["memory"], "notes": "read"})
    assert r.status_code == 200, r.text
    assert (await c.get(f"{URL}/papers", params={"tag": "memory", "q": "attention"})).json()["total"] == 1
    r = (await c.get(f"{URL}/overview", params={"project_id": str(p.id)})).json()
    assert r["records"] == 1 and r["per_year"] == {"2020": 1}
    assert (await c.delete(f"{URL}/papers/{i}")).status_code == 204


async def test_import_and_export_round_trip(make_client):
    c = await make_client()
    r = (await c.post(f"{URL}/import", json={"bibtex": BIB})).json()
    ids = [x["id"] for x in r["items"]]
    assert r["items"][0]["authors"][1] == {"family": "Roe", "given": "Rick"}

    async def out(f, **kw):
        return (await c.post(f"{URL}/export", json={"paper_ids": ids, "format": f, **kw})).json()["text"]

    bib = await out("bibtex")
    assert "@article{Doe2021study," in bib and "pages = {1--5}" in bib
    again = (await c.post(f"{URL}/export", json={"bibtex": bib, "format": "apa"})).json()
    assert again["text"].startswith("Doe, J., & Roe, R. (2021). A study of teams. *Work*, *3*, 1–5.")
    assert (
        "TI  - A study of teams" in await out("ris")
        and json.loads(await out("csl"))[0]["DOI"] == "10.1000/xyz"
    )
    amp = (await c.post(f"{URL}/export", json={"references": [PAPER], "format": "bibtex"})).json()["text"]
    assert r"Attention \& memory" in amp
    r = await c.post(f"{URL}/export", json={"paper_ids": ids, "format": "ris", "download": True})
    assert "references.ris" in r.headers["content-disposition"]
    r = (
        await c.post(f"{URL}/export", json={"references": [{"title": "No details"}], "format": "apa"})
    ).json()
    assert r["items"][0]["missing"]


async def test_citation_check(make_client):
    c = await make_client()
    r = (
        await c.post(
            f"{URL}/check-citations",
            json={"bibtex": BIB, "text": "Teams matter (Doe & Roe, 2021). Others disagree (Khan, 2019)."},
        )
    ).json()
    assert [x["citation"] for x in r["check"]["missing_from_list"]] == ["Khan, 2019"] and r["check"][
        "not_cited"
    ] == []


async def test_matrix_and_gaps(make_client, session):
    c = await make_client()
    p = await s.project(session, c.user)
    ids = [
        await s.upload(c, "a.pdf", s.pdf()),
        await s.upload(c, "b.docx", s.docx(s.PAPER.replace("214", "300"))),
    ]
    r = (await c.post(f"{URL}/matrix", json={"document_ids": ids})).json()
    assert (
        r["total"] == 2
        and r["items"][0]["Checked by reader"] == "no"
        and r["items"][0]["document_id"] == ids[0]
    )
    for f in ("xlsx", "csv", "docx"):
        r = await c.post(f"{URL}/matrix", json={"document_ids": ids, "format": f})
        assert r.status_code == 200 and len(r.content) > 200
    r = await c.post(
        f"{URL}/gaps",
        json={
            "document_ids": ids,
            "project_id": str(p.id),
            "expected": {"population": ["nurses"]},
            "coding": {ids[0]: {"population": ["software staff"]}},
        },
    )
    assert r.status_code == 200, r.text
    g = r.json()["analysis"]
    assert any(x["kind"] == "population" for x in g["gaps"]) and all(
        x["confidence"]["level"] in ("unsupported", "weak") for x in g["gaps"]
    )


async def test_other_tenants_and_subscription(make_client, session, premium_ids):
    a, b, sup = await make_client(), await make_client(), await make_client(role="supervisor")
    p = await s.project(session, a.user, sup.user)
    i = (await a.post(f"{URL}/papers", json={"project_id": str(p.id), "papers": [PAPER]})).json()["items"][0][
        "id"
    ]
    d = [await s.upload(a, "a.txt", s.PAPER.encode()), await s.upload(a, "b.txt", s.PAPER.encode())]
    pid = str(p.id)
    calls = [
        b.get(f"{URL}/papers/{i}"),
        b.patch(f"{URL}/papers/{i}", json={}),
        b.delete(f"{URL}/papers/{i}"),
        b.get(f"{URL}/papers", params={"project_id": pid}),
        b.get(f"{URL}/searches", params={"project_id": pid}),
        b.get(f"{URL}/overview", params={"project_id": pid}),
        b.post(f"{URL}/export", json={"paper_ids": [i]}),
        b.post(f"{URL}/export", json={"project_id": pid}),
        b.post(f"{URL}/matrix", json={"document_ids": d}),
        b.post(f"{URL}/gaps", json={"document_ids": d}),
        b.post(f"{URL}/verify-references", json={"paper_ids": [i]}),
        b.post(f"{URL}/verify-doi", json={"doi": "10.1000/abc", "paper_id": i}),
        b.post(f"{URL}/check-citations", json={"document_id": d[0], "bibtex": BIB}),
        b.post(f"{URL}/papers", json={"project_id": pid, "papers": [PAPER]}),
        b.post(f"{URL}/import", json={"project_id": pid, "bibtex": BIB}),
        b.get(f"{URL}/search", params={"q": "abc", "project_id": pid}),
    ]
    n = len(calls)
    assert [(await x).status_code for x in calls] == [404] * n
    assert (await b.get(f"{URL}/papers")).json()["total"] == 0
    assert (await sup.get(f"{URL}/papers/{i}")).status_code == 200 and (
        await sup.delete(f"{URL}/papers/{i}")
    ).status_code == 404
    premium_ids.clear()
    assert (await a.get(f"{URL}/search", params={"q": "abc"})).status_code == 402 and (
        await a.get(f"{URL}/papers/{i}")
    ).status_code == 200
