import io
import shutil
import sys
import uuid
from types import SimpleNamespace

import docx
import pypdf
import pytest
from PIL import Image

from app.errors import AppError
from app.modules.thesis import export, images, service

API = "/api/v1"
TEXT = """## Aim

RQ1 asks **why** models drift (Smith, 2020) & Lee (2019) found <b>nothing</b>.

- one
- two *it*
  - nested

3. third

| A | B |
|---|---|
| 1 | `x` |

> quoted
"""


@pytest.fixture
async def owned(make_client):
    c = await make_client()
    c.project = (await c.post(f"{API}/projects", json={"title": "Drift: a study"})).json()["id"]
    c.chapters = (await c.get(f"{API}/projects/{c.project}/chapters")).json()["items"]
    c.chapter = f"{API}/chapters/{c.chapters[0]['id']}"
    return c


async def test_versions_conflict_and_restore(owned):
    c, url = owned, owned.chapter
    assert [x["kind"] for x in c.chapters][:2] == ["introduction", "literature_review"]
    r = await c.patch(url, json={"content": "first draft", "base_revision": 1})
    assert r.json()["revision"] == 2 and r.json()["word_count"] == 2
    r = await c.patch(url, json={"content": "lost update", "base_revision": 1})
    assert r.status_code == 409 and r.json()["error"]["details"] == {"revision": 2}
    for text in ("a", "ab", "abc"):
        await c.patch(url, json={"content": text, "autosave": True})
    versions = (await c.get(f"{url}/versions")).json()
    assert versions["total"] == 2 and "content" not in versions["items"][0]
    assert (await c.get(f"{url}/versions/1")).json()["content"] == "first draft"
    r = await c.post(f"{url}/versions/1/restore", json={})
    assert r.json()["content"] == "first draft"
    assert (await c.get(f"{url}/versions/2")).json()["content"] == "abc"
    assert (await c.patch(url, json={"status": "approved"})).status_code == 422
    assert (await c.patch(url, json={"status": "in_review", "title": "Intro"})).json()["title"] == "Intro"


async def test_strangers_get_404(owned, make_client):
    other, url = await make_client(), owned.chapter
    await owned.patch(url, json={"content": "x"})
    comment = (await owned.post(f"{url}/comments", json={"body": "note"})).json()["id"]
    p, sid = f"{API}/projects/{owned.project}", uuid.uuid4()
    calls = [("GET", url), ("PATCH", url), ("DELETE", url), ("GET", f"{url}/versions"), ("GET", f"{url}/versions/1"),
             ("POST", f"{url}/versions/1/restore"), ("GET", f"{url}/comments"), ("POST", f"{url}/comments"),
             ("PATCH", f"{url}/comments/{comment}"), ("DELETE", f"{url}/comments/{comment}"),
             ("POST", f"{url}/assist"), ("GET", f"{url}/suggestions"), ("POST", f"{url}/suggestions/{sid}/accept"),
             ("POST", f"{url}/suggestions/{sid}/reject"), ("GET", f"{p}/chapters"), ("POST", f"{p}/chapters"),
             ("GET", f"{p}/thesis/check"), ("GET", f"{p}/thesis/export"), ("GET", f"{p}/feedback"),
             ("GET", f"{p}/supervisors"), ("POST", f"{p}/supervisors"), ("GET", p), ("PATCH", p), ("DELETE", p),
             ("GET", f"{API}/supervisor/projects/{owned.project}"),
             ("POST", f"{API}/supervisor/chapters/{url.rsplit('/', 1)[1]}/approve"),
             ("POST", f"{API}/supervisor/chapters/{url.rsplit('/', 1)[1]}/request-revision"),
             ("DELETE", f"{API}/supervisor/projects/{owned.project}"), ("PATCH", f"{p}/feedback/{sid}"),
             ("DELETE", f"{p}/supervisors/{sid}"), ("POST", f"{API}/supervisor/invitations/{sid}/decline"),
             ("POST", f"{API}/supervisor/projects/{owned.project}/feedback")]
    body = {"title": "t", "content": "c", "body": "b", "action": "draft", "email": "x@example.org", "revision": 1,
            "resolved": True}
    for method, path in calls:
        r = await other.request(method, path, json=None if method == "GET" else body)
        assert r.status_code == 404, (method, path, r.text)
    assert (await owned.get(url)).json()["content"] == "x"


@pytest.fixture
def gateway(monkeypatch):
    calls = []

    async def complete(**kw):
        calls.append(kw)
        return SimpleNamespace(text="Better text (Ghost, 1999).", model="test-model")

    real = service.load
    monkeypatch.setattr(service, "load", lambda m, p: SimpleNamespace(complete=complete) if m == "ai" else real(m, p))
    return calls


async def test_assist_keeps_ai_text_apart(owned, gateway):
    c, url = owned, owned.chapter
    await c.post(f"{API}/projects/{c.project}/references", json={
        "title": "Drift", "authors": [{"family": "Smith", "given": "A."}], "year": 2020, "venue": "J"})
    await c.patch(url, json={"content": "Mine. Weak bit. Mine too."})
    r = await c.post(f"{url}/assist", json={"action": "improve", "selection": "Weak bit."})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "pending" and s["citation_check"]["missing_from_list"]  # invented source is flagged
    assert "Smith" in gateway[0]["messages"][0]["content"] and gateway[0]["purpose"] == "thesis"
    assert (await c.get(url)).json()["content"] == "Mine. Weak bit. Mine too."
    r = await c.post(f"{url}/suggestions/{s['id']}/accept", json={})
    assert r.json()["chapter"]["content"] == "Mine. Better text (Ghost, 1999). Mine too."
    assert (await c.post(f"{url}/suggestions/{s['id']}/accept", json={})).status_code == 409
    v = (await c.get(f"{url}/versions")).json()["items"]
    assert [x["origin"] for x in v] == ["ai_assisted", "researcher"]
    assert (await c.get(url)).json()["ai_assisted"] is True
    r = await c.get(f"{API}/projects/{c.project}/thesis/export")
    assert "Use of AI assistance" in "\n".join(p.text for p in docx.Document(io.BytesIO(r.content)).paragraphs)


async def test_assist_without_the_ai_area(owned, monkeypatch):
    real = service.load
    monkeypatch.setattr(service, "load", lambda m, p: None if m == "ai" else real(m, p))
    r = await owned.post(f"{owned.chapter}/assist", json={"action": "draft"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "not_configured"


async def test_check_and_export(owned):
    c, base = owned, f"{API}/projects/{owned.project}"
    assert (await c.get(f"{base}/thesis/export")).status_code == 422
    assert (await c.get(f"{base}/thesis/check")).status_code == 422
    await c.patch(c.chapter, json={"content": TEXT})
    await c.post(f"{base}/references", json={"title": "Why drift", "authors": [{"family": "Smith", "given": "Ann"}],
                                             "year": 2020, "venue": "Journal_of_X", "volume": "1", "pages": "1-2"})
    check = (await c.get(f"{base}/thesis/check")).json()
    assert [m["citation"] for m in check["citations"]["missing_from_list"]] == ["Lee, 2019"]
    r = await c.get(f"{base}/thesis/export", params={"format": "docx"})
    document = docx.Document(io.BytesIO(r.content))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "Chapter 1: Introduction" in text and "Smith, A. (2020)" in text and "Use of AI" not in text
    assert "<b>nothing</b>" in text and document.tables[0].cell(1, 1).text == "x" and "3.\tthird" in text
    assert 'filename="Drift-a-study.docx"' in r.headers["content-disposition"]
    r = await c.get(f"{base}/thesis/export", params={"format": "pdf"})
    pdf = "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(r.content)).pages)
    assert "Chapter 1: Introduction" in pdf and "nested" in pdf and "Journal_of_X" in pdf


async def test_pdf_scripts(owned, monkeypatch):
    await owned.patch(owned.chapter, json={"content": "పరిశోధన\n\nअनुसंधान\n\nالبحث العلمي 2020\n\n- عنصر"})
    base = f"{API}/projects/{owned.project}/thesis/export"
    r = await owned.get(base, params={"format": "docx"})
    assert r.status_code == 200 and "w:bidi" in docx.Document(io.BytesIO(r.content)).element.xml
    if shutil.which("fc-list") and export._has_font("ప") and export._has_font("अ") and export._has_font("ع"):
        r = await owned.get(base, params={"format": "pdf"})
        fonts = str([p["/Resources"]["/Font"] for p in pypdf.PdfReader(io.BytesIO(r.content)).pages])
        assert r.status_code == 200 and "/" in fonts
    # Without a font, or without WeasyPrint's libraries, it says so instead of printing boxes.
    monkeypatch.setattr(export, "_has_font", lambda c: c.isascii())
    r = await owned.get(base, params={"format": "pdf"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "pdf_characters_unsupported"
    monkeypatch.setitem(sys.modules, "weasyprint", None)
    r = await owned.get(base, params={"format": "pdf"})
    assert r.status_code == 422


def png(size=(300, 200)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "navy").save(out, "PNG")
    return out.getvalue()


@pytest.mark.parametrize("simple", [False, True])
async def test_images_in_exports(owned, make_client, monkeypatch, simple):
    if simple:
        monkeypatch.setitem(sys.modules, "weasyprint", None)
    c, base = owned, f"{API}/projects/{owned.project}"
    r = await c.post(f"{base}/images", files={"file": ("Figure [1].png", png(), "image/png")})
    assert r.status_code == 201, r.text
    image = r.json()
    foreign = await make_client()
    theirs = (await foreign.post(f"{API}/projects", json={"title": "Theirs"})).json()["id"]
    r = await foreign.post(f"{API}/projects/{theirs}/images", files={"file": ("x.png", png(), "image/png")})
    other = r.json()
    await c.patch(c.chapter, json={"content": f"See {image['markdown']}\n\n![stolen]({other['url']})\n\n"
                                              "![remote](http://169.254.169.254/x.png) ![local](file:///etc/passwd)"})
    r = await c.get(f"{base}/thesis/export", params={"format": "docx"})
    d = docx.Document(io.BytesIO(r.content))
    assert len(d.inline_shapes) == 1 and "[Picture not found: stolen]" in "\n".join(p.text for p in d.paragraphs)
    r = await c.get(f"{base}/thesis/export", params={"format": "pdf"})
    pages = pypdf.PdfReader(io.BytesIO(r.content)).pages
    text = "".join(p.extract_text() for p in pages)
    assert len({i.data for p in pages for i in p.images}) == 1
    assert "[Picture not found: remote]" in text and "root:" not in text
    # access
    assert (await foreign.get(image["url"])).status_code == 404
    assert (await foreign.delete(image["url"])).status_code == 404
    assert (await foreign.get(f"{base}/images")).status_code == 404
    assert (await foreign.post(f"{base}/images", files={"file": ("x.png", png())})).status_code == 404
    assert (await foreign.get(image["url"].replace(c.project, theirs))).status_code == 404
    r = await c.get(image["url"])
    assert r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
    assert (await c.delete(image["url"])).status_code == 204


def test_image_cleaning():
    exif = Image.Exif()
    exif[0x010E] = "secret place"
    out = io.BytesIO()
    Image.new("RGB", (4000, 100)).save(out, "JPEG", exif=exif)
    data, kind, width, _ = images.clean(out.getvalue())
    assert b"secret" not in data and kind == "image/jpeg" and width == 3000
    for bad in (b"<svg onload=alert(1)>", b"", png()[:20]):
        with pytest.raises(AppError):
            images.clean(bad)
