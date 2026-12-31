import json

import pytest

from tests.documents.samples import project, upload

from .samples import FIELDS
from .test_supervision import join

API = "/api/v1"
CSV = b"id,group,score\n" + b"".join(f"{n},{'a' if n % 2 else 'b'},{(n * 7) % 11 + n % 2}\n".encode() for n in range(1, 25))
FREEZE = "# made by pip\nnumpy==2.1.0\npandas==2.2.3\nscikit_learn==1.5.2\n-e git+https://user:SECRET@host/x.git#egg=x\nrequests\n"
SESSION = "R version 4.4.1 (2024-06-14)\nPlatform: x86_64-pc-linux-gnu\nattached base packages:\n[1] lme4_1.1-35.5 Matrix_1.7-0\n"


@pytest.fixture
async def lab(make_client, session):
    c = await make_client()
    p = await project(session, c.user)
    return c, p, f"{API}/projects/{p.id}/repro"


async def dataset(c, p, url, data=CSV, name="scores.csv", **kw):
    return await c.post(f"{url}/datasets", json={"document_id": await upload(c, name, data, p.id), **kw})


async def test_dataset_versions(lab):
    c, p, url = lab
    a = await dataset(c, p, url, note="As downloaded")
    assert a.status_code == 201, a.text
    assert a.json()["label"] == "D1" and a.json()["origin"] == "measured" and a.json()["data"]["rows"] == 24
    b = await dataset(c, p, url, CSV.replace(b"\n3,a,", b"\n3,b,") + b"25,a,3\n", "clean.csv", parent="D1")
    assert b.json()["data"]["parent"] == "D1"
    assert (await dataset(c, p, url)).json()["error"]["code"] == "already_there"
    d = (await c.post(f"{url}/datasets/compare", json={"first": "D1", "second": "D2", "key": "id"})).json()
    assert d["rows_added"] == 1 and d["cells_changed_by_column"] == {"group": 1} and "cells" not in d
    d = (await c.post(f"{url}/datasets/compare", json={"first": "D1", "second": "D2", "key": "id", "show_values": True})).json()
    assert d["cells"][0]["to"] == "b"
    assert (await c.post(f"{url}/datasets/compare", json={"first": "D1", "second": "D1"})).status_code == 422
    rid = a.json()["id"]
    assert (await c.delete(f"{url}/records/{rid}")).json()["error"]["code"] == "in_use"


async def test_environments_keep_versions_only(lab):
    c, _, url = lab
    a = (await c.post(f"{url}/environments", json={"name": "Laptop", "text": FREEZE, "python": "3.12"})).json()
    assert a["data"]["packages"] == {"numpy": "2.1.0", "pandas": "2.2.3", "scikit-learn": "1.5.2"} and a["data"]["without_version"] == ["requests"]
    assert "SECRET" not in json.dumps(a)
    r = (await c.post(f"{url}/environments", json={"name": "R", "text": SESSION})).json()
    assert r["data"]["r"] == "4.4.1" and r["data"]["packages"] == {"Matrix": "1.7-0", "lme4": "1.1-35.5"}
    await c.post(f"{url}/environments", json={"name": "Server", "text": FREEZE.replace("2.1.0", "2.2.0"), "python": "3.12"})
    d = (await c.get(f"{url}/environments/compare", params={"first": "E1", "second": "E3"})).json()
    assert d["packages_changed"] == {"numpy": ["2.1.0", "2.2.0"]} and d["same"] is False
    assert (await c.post(f"{url}/environments", json={"name": "x", "text": "nothing to see"})).status_code == 422


@pytest.mark.parametrize("field", FIELDS)
async def test_runs_of_every_field_are_compared_as_stated(lab, field):
    c, p, url = lab
    await dataset(c, p, url)
    metric = {"computer-science-ai": "accuracy", "physical-sciences": "chi2", "engineering-technology": "max_stress"}.get(field, "estimate")
    run = {"name": f"Model for {field}", "seed": 7, "datasets": ["D1"], "metrics": {metric: 0.812}, "code": {"url": "https://example.org/repo", "version": "a1b2c3d"}, "outputs": [{"name": "t.csv", "sha256": "A" * 64}]}
    assert (await c.post(f"{url}/experiments", json=run)).status_code == 201
    await c.post(f"{url}/experiments", json={**run, "seed": 8, "metrics": {metric: 0.8125}, "outputs": [{"name": "t.csv", "sha256": "b" * 64}]})
    r = (await c.post(f"{url}/experiments/compare", json={"first": "X1", "second": "X2"})).json()
    assert r["data"]["verdict"] == "did_not_match" and r["data"]["setting_differs"] == {"seed": [7, 8]} and r["origin"] == "stated"
    r = (await c.post(f"{url}/experiments/compare", json={"first": "X1", "second": "X2", "tolerance": 0.01})).json()
    assert r["data"]["verdict"] == "matched_within_tolerance" and r["data"]["files_different"] == ["t.csv"]
    t = (await c.get(f"{url}/experiments/X1/trace")).json()
    assert t["complete"] is False and t["steps"][0]["label"] == "D1" and "environment" in t["steps"][-1]["missing"]
    s = (await c.get(url)).json()["status"]
    assert s["results"] == 2 and s["matched"] == 2


async def test_statistics_are_really_run_again(lab):
    c, p, url = lab
    doc = await upload(c, "scores.csv", CSV, p.id)
    body = {"test": "t_independent", "params": {"group": "group", "outcome": "score"}, "project_id": str(p.id), "charts": False}
    run = (await c.post(f"{API}/statistics/run", json={**body, "document_id": doc})).json()
    typed = (await c.post(f"{API}/statistics/run", json={**body, "data": {"group": list("aaabbb"), "score": [1, 2, 3, 4, 5, 7]}})).json()
    assert (await c.get(url)).json()["status"]["repeated"] == 0
    r = await c.post(f"{url}/statistics/{run['id']}/repeat", json={})
    assert r.status_code == 201, r.text
    d = r.json()["data"]
    assert r.json()["origin"] == "measured" and d["verdict"] == "matched_exactly" and d["compared"] > 10 and d["environment"]["same"]
    assert (await c.post(f"{url}/statistics/{typed['id']}/repeat", json={})).json()["error"]["code"] == "data_not_kept"
    s = (await c.get(url)).json()["status"]
    assert (s["results"], s["repeated"], s["matched"]) == (2, 1, 1)
    assert (await c.get(f"{url}/report", params={"format": "docx"})).content[:2] == b"PK"
    assert "1 of 2 results were repeated" in (await c.get(f"{url}/report", params={"format": "md"})).text
    assert (await c.get(f"{url}/report", params={"format": "json"})).json()["records"][0]["kind"] == "repeat"


async def test_a_changed_value_is_a_mismatch(lab, session):
    from app.modules.statistics.models import StatisticsRun

    c, p, url = lab
    doc = await upload(c, "scores.csv", CSV, p.id)
    run = (await c.post(f"{API}/statistics/run", json={"test": "t_independent", "params": {"group": "group", "outcome": "score"}, "project_id": str(p.id), "document_id": doc, "charts": False})).json()
    import uuid
    row = await session.get(StatisticsRun, uuid.UUID(run["id"]))
    row.result = {**row.result, "p": row.result["p"] / 2}
    await session.commit()
    d = (await c.post(f"{url}/statistics/{run['id']}/repeat", json={})).json()["data"]
    assert d["verdict"] == "did_not_match" and [x["value"] for x in d["differences"]] == ["p"]


async def test_code_is_read_and_never_run(lab, tmp_path):
    c, _, url = lab
    mark = tmp_path / "ran"
    script = f"import numpy as np\nopen({str(mark)!r}, 'w').write('x')\nx = np.random.normal(size=3)\n".encode()
    nb = json.dumps({"nbformat": 4, "metadata": {}, "cells": [{"cell_type": "code", "source": ["open('/home/me/data.csv')"], "execution_count": 3, "outputs": []}, {"cell_type": "code", "source": ["1/0"], "execution_count": 1, "outputs": [{"output_type": "error"}]}]}).encode()
    r = await c.post(f"{url}/scan", files=[("files", ("../a.py", script)), ("files", ("b.ipynb", nb))])
    assert r.status_code == 201, r.text
    d = r.json()["data"]
    assert not mark.exists() and d["need_attention"] == ["a.py"] and len(d["files"][0]["sha256"]) == 64
    assert any("out of order" in i for i in d["notebooks"][0]["issues"]) and any("one computer" in i for i in d["notebooks"][0]["issues"])
    assert any("a.py uses random numbers" in t["text"] for t in (await c.get(url)).json()["status"]["to_do"])
    assert (await c.post(f"{url}/scan", files=[("files", ("a.exe", b"x"))])).status_code == 422


async def test_the_record_of_the_plugin_is_imported_once(lab, tmp_path):
    """Made by the real plugin code: a script is run and repeated on this computer, then its record is uploaded."""
    from app.modules.documents.engine_bridge import load_engine

    load_engine()
    from phdri import repro

    root = tmp_path / "study"
    root.mkdir()
    (root / "d.csv").write_bytes(CSV)
    (root / "a.py").write_text("open('out.csv','w').write('m\\n1.5\\n')")
    import os
    old = os.environ.get("PHDRI_ALLOWED_ROOTS")
    os.environ["PHDRI_ALLOWED_ROOTS"] = str(tmp_path)
    try:
        repro.add_dataset(root, "d.csv")
        rid = repro.run(root, ["python", "a.py"], inputs=["d.csv"], outputs=["out.csv"], seed=1)["id"]
        repro.check(root, rid)
        repro.log(root, {"name": "On the cluster", "metrics": {"auc": 0.9}})
    finally:
        os.environ.pop("PHDRI_ALLOWED_ROOTS") if old is None else os.environ.__setitem__("PHDRI_ALLOWED_ROOTS", old)
    data = (root / ".phd-research" / "repro.json").read_bytes()
    c, _, url = lab
    r = await c.post(f"{url}/import", files={"file": ("repro.json", data)})
    assert r.status_code == 200 and r.json() == {"added": 5, "already_here": 0}, r.text
    assert (await c.post(f"{url}/import", files={"file": ("repro.json", data)})).json() == {"added": 0, "already_here": 5}
    x = (await c.get(url)).json()
    run = next(e for e in x["records"] if e["title"] == "python a.py")
    assert run["data"]["datasets"] == ["D1"] and run["data"]["environment"] == "E1" and run["origin"] == "imported"
    assert (await c.get(f"{url}/experiments/{run['label']}/trace")).json()["complete"] is True
    assert (x["status"]["results"], x["status"]["matched"]) == (2, 1)
    assert (await c.post(f"{url}/import", files={"file": ("repro.json", b'{"a": 1}')})).status_code == 422


async def test_access_and_refusals(lab, make_client):
    c, p, url = lab
    mate, reader, stranger = [await make_client() for _ in range(3)]
    await join(c, p.id, mate)
    await join(c, p.id, reader, "viewer")
    env = {"name": "E", "text": "numpy==1.0"}
    mine = (await c.post(f"{url}/environments", json=env)).json()
    theirs = (await mate.post(f"{url}/environments", json=env)).json()
    assert theirs["label"] == "E2" and (await reader.get(url)).status_code == 200
    assert (await reader.post(f"{url}/environments", json=env)).status_code == 404 and (await stranger.get(url)).status_code == 404
    assert (await mate.delete(f"{url}/records/{mine['id']}")).status_code == 404 and (await c.delete(f"{url}/records/{theirs['id']}")).status_code == 204
    r = await c.post(f"{url}/experiments", json={"name": "x", "log": "API_KEY=abc123"})
    assert r.status_code == 422
    assert (await c.post(f"{url}/experiments", json={"name": "x", "datasets": ["D9"]})).status_code == 404
    other = await project_of(stranger)
    doc = await upload(stranger, "s.csv", CSV, other)
    assert (await c.post(f"{url}/datasets", json={"document_id": doc})).status_code == 404


async def project_of(c):
    return (await c.post(f"{API}/projects", json={"title": "Other"})).json()["id"]
