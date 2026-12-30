import io

import docx
import pypdfium2

from app.errors import AppError
from app.modules.reports import service
from tests.documents import samples as s

URL = "/api/v1/reports"
DATA = {"g": ["a", "b"] * 15, "y": [i * 0.37 % 5 for i in range(30)]}


def pdf_text(data: bytes) -> str:
    d = pypdfium2.PdfDocument(data)
    return "\n".join(d[i].get_textpage().get_text_range() for i in range(len(d)))


async def make(c, **body):
    r = await c.post(URL, json={"title": "My report", **body})
    assert r.status_code == 201, r.text
    j = r.json()
    files = {}
    for f in ("docx", "pdf"):
        d = await c.get(f"{URL}/{j['id']}/download", params={"format": f})
        assert d.status_code == 200, d.text
        files[f] = d.content
    return j, files


async def test_report_from_analysis_papers_and_references(make_client, session):
    c = await make_client()
    p = await s.project(session, c.user)
    run = (
        await c.post(
            "/api/v1/statistics/run",
            json={"test": "t_independent", "params": {"outcome": "y", "group": "g"}, "data": DATA},
        )
    ).json()
    paper = await s.upload(c, "p.pdf", s.pdf())
    ref = (
        await c.post(
            "/api/v1/literature/papers",
            json={
                "papers": [
                    {
                        "title": "A study",
                        "authors": [{"family": "Öz", "given": "Ayşe"}],
                        "year": 2020,
                        "container": "Work",
                        "volume": "1",
                        "pages": "1-2",
                    }
                ]
            },
        )
    ).json()["items"][0]["id"]
    j, files = await make(c, project_id=str(p.id), run_ids=[run["id"]], document_ids=[paper], paper_ids=[ref])
    assert j["kind"] == "evidence" and "dataset " + run["dataset_sha256"][:12] in j["markdown"]
    t = run["result"]["statistic"]["t"]
    text = pdf_text(files["pdf"])
    d = docx.Document(io.BytesIO(files["docx"]))
    text = " ".join(text.split())
    for whole in (
        text,
        "\n".join(x.text for x in d.paragraphs)
        + "\n".join(x.text for tb in d.tables for r in tb.rows for x in r.cells),
    ):
        assert (
            f"{t:.4g}" in whole
            and "Öz, A. (2020)" in whole
            and "Remote Work and Burnout" in whole
            and "Provenance" in whole
        )
    assert (
        len(d.inline_shapes) == 1 and "/tmp" not in d.element.xml and "/tmp" not in text and "/tmp" not in j["markdown"]
    )


async def test_number_without_a_source_is_refused(make_client):
    c = await make_client()
    r = await c.post(
        URL,
        json={"title": "x", "sections": [{"heading": "Results", "paragraphs": ["Burnout fell by 31.5 %."]}]},
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsourced_number"
    r = await c.post(
        URL,
        json={
            "title": "x",
            "sections": [{"heading": "Results", "claims": ["C1"]}],
            "claims": [{"id": "C1", "type": "evidence", "text": "Burnout fell by 31.5 %."}],
        },
    )
    assert r.json()["error"]["code"] == "unsourced_evidence"
    j, files = await make(
        c,
        sections=[{"heading": "Results", "claims": ["C1"], "table": {"columns": ["a", "b"], "rows": [[1, None]]}}],
        claims=[
            {
                "id": "C1",
                "type": "evidence",
                "text": "Burnout fell by 31.5 %.",
                "source": {"doi": "10.1000/xyz", "page": 4},
            }
        ],
    )
    assert "doi:10.1000/xyz, p. 4" in pdf_text(files["pdf"]).replace("\r\n", " ")


async def test_ai_text_is_labelled(make_client):
    c = await make_client()
    md = "## Gaps\n\nSome *text* with **bold** and `code`.\n\n- one\n- two\n  1. deep\n\n> quote\n\n| A | B |\n|---|---|\n| 1 | <b>x</b> |\n\n```\nx = 1\n```\n\n![x](/etc/passwd)\n\n中文 and Ελληνικά"  # noqa: E501
    j, files = await make(c, markdown=md, origin="ai")
    text = pdf_text(files["pdf"])
    assert (
        "AI-generated draft" in text
        and "AI-generated draft" in docx.Document(io.BytesIO(files["docx"])).element.xml
        and "<b>x</b>" in text
        and "Ελληνικά" in text
    )
    j, files = await make(c, markdown=md)
    assert "AI-generated" not in pdf_text(files["pdf"])


async def test_scripts_the_plain_pdf_cannot_print(make_client, monkeypatch):
    c = await make_client()
    monkeypatch.setattr(service.thesis, "to_pdf", lambda t: b"%PDF shaped " + str(len(t.images)).encode())
    _, files = await make(c, markdown="తెలుగు పరిశోధన")
    assert files["pdf"].startswith(b"%PDF shaped") and files["docx"]

    def no_font(_):
        raise AppError(422, "pdf_characters_unsupported", "No font.")

    monkeypatch.setattr(service.thesis, "to_pdf", no_font)
    r = (await c.post(URL, json={"title": "x", "markdown": "తెలుగు పరిశోధన"})).json()
    assert r["formats"] == ["docx"] and "Word" in r["pdf_problem"]
    assert (await c.get(f"{URL}/{r['id']}/download", params={"format": "pdf"})).status_code == 422


async def test_wide_and_long_tables(make_client):
    c = await make_client()
    _, files = await make(
        c,
        sections=[
            {
                "heading": "T",
                "table": {
                    "columns": [f"Column {i}" for i in range(12)],
                    "rows": [["word " * 40] * 12] * 3 + [["1"] * 12] * 80,
                },
            },
            {"heading": "After"},
        ],
    )
    assert "After" in pdf_text(files["pdf"])


async def test_render_for_other_modules():
    assert (await service.render_markdown("T", "# T\n\nText", "pdf")).startswith(b"%PDF") and (
        await service.render_markdown("T", "# T\n\nText", "docx")
    ).startswith(b"PK")


async def test_tenants_and_subscription(make_client, session, stored, premium_ids):
    import asyncio

    a, b, sup = await make_client(), await make_client(), await make_client(role="supervisor")
    p = await s.project(session, a.user, sup.user)
    j, _ = await make(a, markdown="Text", project_id=str(p.id))
    run = (
        await a.post(
            "/api/v1/statistics/run",
            json={"test": "shapiro", "params": {"outcome": "y"}, "data": DATA, "charts": False},
        )
    ).json()["id"]
    i = j["id"]
    for x in (
        b.get(f"{URL}/{i}"),
        b.get(f"{URL}/{i}/download"),
        b.delete(f"{URL}/{i}"),
        b.get(URL, params={"project_id": str(p.id)}),
        b.post(URL, json={"title": "x", "run_ids": [run]}),
        b.post(URL, json={"title": "x", "markdown": "x", "project_id": str(p.id)}),
    ):
        assert (await x).status_code == 404
    assert (
        (await sup.get(f"{URL}/{i}/download")).status_code == 200
        and (await sup.delete(f"{URL}/{i}")).status_code == 404
        and (await b.get(URL)).json()["total"] == 0
    )
    premium_ids.clear()
    assert (await a.post(URL, json={"title": "x", "markdown": "x"})).status_code == 402
    assert len(stored()) == 2 and (await a.delete(f"{URL}/{i}")).status_code == 204
    await asyncio.sleep(0.05)
    assert stored() == []
