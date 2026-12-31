"""The reproducibility record of a project.

Uploaded code is never executed. Only the statistics that NexScholar ran itself are repeated here, in the limited engine process.
Everything else is what a researcher states, and is shown as such. A result counts as repeated only after a repeat that matches.
"""

from __future__ import annotations

import json
import math
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, NotFound
from app.models import Project, User
from app.modules.documents import service as documents
from app.modules.documents.models import Document
from app.modules.documents.sandbox import run_engine
from app.modules.statistics.models import StatisticsRun

from .models import ReproRecord

LETTER = {"dataset": "D", "environment": "E", "experiment": "X", "repeat": "C", "scan": "S"}
VERDICTS = {
    "matched_exactly": "The repeat gave the same values.",
    "matched_within_tolerance": "The repeat agrees within the tolerance. Name the tolerance when you report it.",
    "did_not_match": "The results differ. Look for unset seeds, changed packages, parallel work, or data that changed.",
    "not_comparable": "The two runs share no metric or output that could be compared.",
}
MOST = 2000


async def records(session: AsyncSession, project_id: uuid.UUID) -> list[ReproRecord]:
    rows = list(await session.scalars(select(ReproRecord).where(ReproRecord.project_id == project_id)))
    return sorted(rows, key=lambda r: (r.label[0], int(r.label[1:])))


async def by_label(session: AsyncSession, project_id: uuid.UUID, label: str, kind: str) -> ReproRecord:
    r = await session.scalar(select(ReproRecord).where(ReproRecord.project_id == project_id, ReproRecord.label == label, ReproRecord.kind == kind))
    if r is None:
        raise NotFound(f"{kind.capitalize()} {label}"[:60])
    return r


async def add(session: AsyncSession, project_id: uuid.UUID, user: User, kind: str, title: str, data: dict, origin: str, note: str = "") -> ReproRecord:
    await session.execute(select(Project.id).where(Project.id == project_id).with_for_update())  # numbers are given one at a time
    labels = list(await session.scalars(select(ReproRecord.label).where(ReproRecord.project_id == project_id)))
    if len(labels) >= MOST:
        raise AppError(409, "too_many_records", f"A project keeps at most {MOST} entries. Delete old ones first.")
    n = max([int(x[1:]) for x in labels if x[0] == LETTER[kind]], default=0) + 1
    row = ReproRecord(project_id=project_id, kind=kind, label=f"{LETTER[kind]}{n}", title=title[:300], note=note, origin=origin, data=data, author_id=user.id, author_name=user.name)
    session.add(row)
    await session.flush()
    return row


# ---------- environments

_PIN = re.compile(r"^\s*-?\s*([A-Za-z0-9][\w.\-]*)(?:\[[^\]]*\])?\s*={1,3}\s*([\w.+!\-]+)")  # pip and conda
_R = re.compile(r"\b([A-Za-z][A-Za-z0-9.]*[A-Za-z0-9])_(\d[\w.\-]*)")  # R sessionInfo()


def packages(text: str) -> tuple[dict, list[str], dict]:
    """Names and versions from pip freeze, a requirements or conda file, or R's sessionInfo(). Nothing else of the text is kept."""
    found, loose, told = {}, [], {}
    for line in text.splitlines():
        s = line.split("#")[0].strip()
        if m := re.search(r"\bR version (\d[\d.]*)", s):
            told["r"] = m[1]
        if m := re.match(r"(?:Running under|Platform):\s*(.{3,100})", s):
            told["platform"] = m[1]
        if m := _PIN.match(s):
            if m[1].lower() == "python":
                told["python"] = m[2]
            else:
                found[m[1].lower().replace("_", "-")] = m[2]
        elif re.match(r"\[\d+\]", s) and (hits := _R.findall(s)):
            found.update(hits)
        elif m := re.match(r"^-?\s*([A-Za-z0-9][\w.\-]*)\s*(?:[<>~!]=?.*)?$", s):
            if m[1].lower() not in ("name", "channels", "dependencies", "pip", "defaults", "conda-forge") and ":" not in s:
                loose.append(m[1])
    return dict(sorted(found.items())), loose[:100], told


def compare_environments(a: dict, b: dict) -> dict:
    pa, pb = a.get("packages") or {}, b.get("packages") or {}
    out = {k: [a.get(k), b.get(k)] for k in ("python", "r", "platform") if a.get(k) != b.get(k)}
    out["packages_changed"] = {k: [pa[k], pb[k]] for k in pa if k in pb and pa[k] != pb[k]}
    out["packages_only_first"], out["packages_only_second"] = sorted(set(pa) - set(pb)), sorted(set(pb) - set(pa))
    out["same"] = not any(out.values())
    return out


# ---------- comparing results


def flatten(x, path="") -> dict:
    if isinstance(x, dict):
        return {k2: v2 for k, v in x.items() for k2, v2 in flatten(v, f"{path}.{k}" if path else str(k)).items()}
    if isinstance(x, list):
        return {k2: v2 for n, v in enumerate(x) for k2, v2 in flatten(v, f"{path}[{n + 1}]").items()}
    return {path: x}


def compare_values(old: dict, new: dict, tolerance: float) -> dict:
    a, b = flatten(old), flatten(new)
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    exact, near, off = 0, 0, []
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k), b.get(k)
        if k in a and k in b and x == y:
            exact += 1
        elif number(x) and number(y) and tolerance > 0 and math.isclose(x, y, rel_tol=tolerance, abs_tol=tolerance):
            near += 1
        else:
            off.append({"value": k, "before": x, "after": y})
    total = exact + near + len(off)
    verdict = "not_comparable" if not total else "did_not_match" if off else "matched_within_tolerance" if near else "matched_exactly"
    return {"verdict": verdict, "compared": total, "identical": exact, "within_tolerance": near, "different": len(off), "differences": off[:100], "tolerance": tolerance}


async def repeat_statistics(session: AsyncSession, user: User, run: StatisticsRun, tolerance: float) -> dict:
    """Run a stored analysis again on the same bytes and compare every value."""
    if run.document_id is None:
        raise AppError(409, "data_not_kept", "This analysis used typed values, and those are not kept. Upload them as a file and run it on that.")
    doc = await session.get(Document, run.document_id)
    if doc is None or doc.sha256 != run.dataset_sha256:
        raise AppError(409, "data_changed", "The dataset of this analysis is not here any more in the same version, so a repeat would test nothing.")
    data = await documents.get_bytes(doc)
    before = {k: v for k, v in run.result.items() if k != "provenance"}
    old = run.result.get("provenance") or {}
    args = {"test": run.test, "params": run.params, "alpha": run.alpha, "charts": False, "file": "dataset" + doc.ext, "sheet": run.output.get("sheet")}
    r = (await run_engine("statistics", args, {"dataset" + doc.ext: data})).result["result"]
    now = r.pop("provenance", {}) or {}
    versions = lambda p: {"python": p.get("python"), "packages": p.get("packages") or {}}  # noqa: E731
    return {**compare_values(before, r, tolerance), "statistics_run": str(run.id), "test": run.test, "dataset_sha256": run.dataset_sha256,
            "first_run_at": old.get("computed_at"), "environment": compare_environments(versions(old), versions(now)), "ran_in": versions(now)}


def compare_experiments(a: ReproRecord, b: ReproRecord, tolerance: float) -> dict:
    """Two runs as they were stated. Shared metrics and file hashes are compared; what differs in the setting is listed."""
    x, y = a.data, b.data
    metrics = [k for k in x["metrics"] if k in y["metrics"]]
    files = {o["name"]: o["sha256"] for o in y["outputs"] if o["sha256"]}
    shared = [o for o in x["outputs"] if o["sha256"] and o["name"] in files]
    r = compare_values({"metrics": {k: x["metrics"][k] for k in metrics}} if metrics else {}, {"metrics": {k: y["metrics"][k] for k in metrics}} if metrics else {}, tolerance)
    bad = [o["name"] for o in shared if files[o["name"]] != o["sha256"]]
    if shared:
        r["compared"] += len(shared)
        r["identical"] += len(shared) - len(bad)
        # A file with other bytes can still hold values that agree, and only the metrics can show that.
        if bad and r["verdict"] in ("matched_exactly", "not_comparable"):
            r["verdict"] = "matched_within_tolerance" if metrics and tolerance > 0 else "did_not_match"
        elif r["verdict"] == "not_comparable":
            r["verdict"] = "matched_exactly"
    setting = {k: [x.get(k), y.get(k)] for k in ("seed", "datasets", "environment", "code", "params") if x.get(k) != y.get(k)}
    return {**r, "runs": [a.label, b.label], "files_different": bad, "setting_differs": setting, "same_setting": not setting}


# ---------- status and report


def trace(rows: list[ReproRecord], x: ReproRecord) -> list[dict]:
    """From an experiment back to its data, code and environment, with what is missing on the way."""
    known, out = {r.label: r for r in rows}, []
    for label in x.data.get("datasets", []):
        seen = set()
        while label and label not in seen and (d := known.get(label)):
            seen.add(label)
            out.append({"role": "data" if len(seen) == 1 else "earlier version", "label": d.label, "title": d.title, "sha256": d.data.get("sha256"), "missing": None})
            label = d.data.get("parent")
    code = x.data.get("code") or {}
    out.append({"role": "code", "label": None, "title": code.get("url") or code.get("name") or "", "version": code.get("version"), "missing": None if code.get("version") else "No version of the code is recorded."})
    e = known.get(x.data.get("environment") or "")
    out.append({"role": "environment", "label": e.label if e else None, "title": e.title if e else "", "missing": None if e else "No environment is recorded."})
    if not x.data.get("datasets"):
        out.insert(0, {"role": "data", "label": None, "title": "", "missing": "No dataset is named."})
    return out


def status(rows: list[ReproRecord], runs: list[StatisticsRun]) -> dict:
    by = lambda k: [r for r in rows if r.kind == k]  # noqa: E731
    tested, matched = set(), set()
    for c in by("repeat"):  # in the order they were made: the last repeat of a result counts
        keys = c.data.get("runs") or [c.data.get("statistics_run") or c.data.get("run")]
        tested |= set(keys)
        (matched.update if c.data["verdict"].startswith("matched") else matched.difference_update)(keys)
    results = [str(r.id) for r in runs] + [x.label for x in by("experiment") if x.data["status"] == "succeeded"]
    todo = []
    for x in by("experiment"):
        gaps = [t["missing"] for t in trace(rows, x) if t["missing"]] + (["No seed is given, although the method may use random numbers."] if x.data.get("seed") is None and not x.data.get("no_randomness") else [])
        todo += [{"label": x.label, "title": x.title, "text": g} for g in gaps]
    for s in by("scan"):
        todo += [{"label": s.label, "title": s.title, "text": f"{f} uses random numbers without a fixed seed."} for f in s.data.get("need_attention", [])]
        todo += [{"label": s.label, "title": s.title, "text": i} for nb in s.data.get("notebooks", []) for i in nb["issues"]]
    if results and not by("environment"):
        todo.append({"label": None, "title": "", "text": "Record the environment of your own analyses: the output of pip freeze or sessionInfo()."})
    left = [r for r in results if r not in tested]
    if left:
        todo.append({"label": None, "title": "", "text": f"{len(left)} results have never been repeated."})
    return {"results": len(results), "repeated": len([r for r in results if r in tested]), "matched": len([r for r in results if r in matched]), "to_do": todo[:100],
            "note": "A match shows that the calculation can be repeated. It does not show that the method or the conclusion is right."}


def _cell(x) -> str:
    return " ".join(str("" if x is None else x).split()).replace("|", "\\|").replace("<", "&lt;")


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *["| " + " | ".join(map(_cell, r)) + " |" for r in rows], ""] if rows else ["None recorded.", ""]


def report(project: Project, rows: list[ReproRecord], runs: list[StatisticsRun]) -> str:
    s, by = status(rows, runs), lambda k: [r for r in rows if r.kind == k]
    names = {str(r.id): r.title for r in runs}
    out = [f"# Reproducibility report: {_cell(project.title)}", "", f"{s['matched']} of {s['results']} results were repeated with matching values. " + s["note"], ""]
    out += ["## Data", "", *_table(["ID", "Name", "Rows", "Columns", "SHA-256", "Made from", "Note"], [[d.label, d.title, d.data.get("rows"), len(d.data.get("columns") or []), (d.data.get("sha256") or "")[:16], d.data.get("parent"), d.note] for d in by("dataset")])]
    out += ["## Statistics run in NexScholar", "", *_table(["Analysis", "Dataset", "Alpha", "Settings", "Date"], [[r.title, r.dataset_name or "typed values", r.alpha, json.dumps(r.params, ensure_ascii=False), f"{r.created_at:%Y-%m-%d}"] for r in runs])]
    out += ["## Runs outside NexScholar, as stated", "", *_table(["ID", "Name", "Status", "Seed", "Data", "Code", "Environment", "Settings", "Metrics"], [
        [x.label, x.title, x.data["status"], x.data.get("seed"), ", ".join(x.data.get("datasets") or []), " ".join(filter(None, [(x.data.get("code") or {}).get("url") or (x.data.get("code") or {}).get("name"), (x.data.get("code") or {}).get("version")])), x.data.get("environment"),
         json.dumps(x.data.get("params") or {}, ensure_ascii=False), json.dumps(x.data.get("metrics") or {}, ensure_ascii=False)] for x in by("experiment")])]
    out += ["## Repeats", "", *_table(["ID", "What", "Result", "Tolerance", "How it is known", "Date"], [
        [c.label, " and ".join(c.data["runs"]) if c.data.get("runs") else names.get(c.data.get("statistics_run"), c.title), c.data["verdict"].replace("_", " "), c.data.get("tolerance"), {"measured": "run again here", "stated": "from stated values", "imported": "from the plugin's record"}[c.origin], f"{c.created_at:%Y-%m-%d}"] for c in by("repeat")])]
    out += ["## Environments", "", *_table(["ID", "Name", "Python", "R", "Platform", "Packages"], [[e.label, e.title, e.data.get("python"), e.data.get("r"), e.data.get("platform"), len(e.data.get("packages") or {})] for e in by("environment")])]
    out += ["## Code that was read", "", *_table(["ID", "File", "Random numbers", "SHA-256"], [[c.label, f["file"], f["state"], (f.get("sha256") or "")[:16]] for c in by("scan") for f in c.data.get("files", [])])]
    out += ["## Open points", "", *([f"- {(t['label'] + ': ') if t['label'] else ''}{_cell(t['text'])}" for t in s["to_do"]] or ["None found by the checks."]), ""]
    return "\n".join([*out, "## What this does not cover", "", "- Whether the method, the code or the conclusions are right.", "- Runs outside NexScholar: their values are as stated and were not checked.", "- Hardware, drivers and manual steps that nobody recorded.", "- Replication, which means new data.", ""])


# ---------- the plugin's own record


async def take_in(session: AsyncSession, project_id: uuid.UUID, user: User, st: dict) -> dict:
    """Add repro.json of the plugin. Entries that are here already are skipped, so a newer copy can be imported again."""
    if sum(len(st[k]) for k in ("datasets", "environments", "runs", "log")) > 500:
        raise AppError(422, "too_large", "This record has more than 500 entries.")
    have = {(r.data.get("source") or {}).get("key"): r for r in await records(session, project_id) if r.origin == "imported"}
    made, names = 0, {}

    async def put(kind, x, title, data, note=""):
        nonlocal made
        key = f"{st['created']}/{x['id']}/{x['at']}"
        if key not in have:
            have[key] = await add(session, project_id, user, kind, title, {**data, "source": {"key": key, "id": x["id"], "at": x["at"]}}, "imported", note)
            made += 1
        names[x["id"]] = have[key].label

    text = lambda v, n=300: str(v if v is not None else "")[:n]  # noqa: E731
    for d in st["datasets"]:
        await put("dataset", d, text(d["name"]), {"sha256": d["sha256"], "rows": d["rows"], "columns": d["columns"][:500], "parent": names.get(d.get("parent"))}, text(d.get("note"), 2000))
    for e in st["environments"]:
        await put("environment", e, text(f"Python {e['python']}, {e['platform']}"), {"python": text(e["python"]), "platform": text(e["platform"]), "r": text((e.get("r") or {}).get("version")) or None, "packages": {str(k): str(v) for k, v in dict(e["packages"]).items()}})
    data_by_hash = {d["sha256"]: names[d["id"]] for d in st["datasets"]}
    files = lambda x, k: [{"name": text(f["path"]), "sha256": f["sha256"]} for f in x.get(k) or []]  # noqa: E731
    for r in st["runs"]:
        git, code = r.get("git") or {}, files(r, "code")
        await put("experiment", r, text(" ".join(r["argv"])), {
            "status": "succeeded" if r["status"] == "succeeded" else "failed", "seed": r.get("seed"), "params": {}, "metrics": {}, "outputs": files(r, "outputs"),
            "datasets": list(dict.fromkeys(data_by_hash[f["sha256"]] for f in r["inputs"] if f["sha256"] in data_by_hash)), "environment": names.get(r["environment"]),
            "code": {"name": ", ".join(f["name"] for f in code), "version": git.get("commit") or (code[0]["sha256"] if code else None), "url": None}, "log": "", "ran_at": r["at"]}, text(r.get("note"), 2000))
        for n, c in enumerate(r.get("checks") or [], 1):
            good = c["verdict"] if c["verdict"] in VERDICTS else "did_not_match"
            await put("repeat", {"id": f"{r['id']}.{n}", "at": c["at"]}, text(f"Repeat of {names[r['id']]}"), {"verdict": good, "run": names[r["id"]], "tolerance": c.get("tolerance"), "same_environment": c.get("same_environment"), "outputs": c.get("outputs") or []})
    for x in st["log"]:
        await put("experiment", x, text(x["name"]), {"status": "succeeded", "seed": x.get("seed"), "params": x.get("params") or {}, "metrics": x.get("metrics") or {}, "outputs": files(x, "outputs"),
                                                     "datasets": [], "environment": None, "code": {}, "log": "", "ran_at": x["at"]}, text(x.get("note"), 2000))
    return {"added": made, "already_here": len(names) - made}
