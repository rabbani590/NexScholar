"""From coded papers to a graph in which every link says where it comes from."""

from __future__ import annotations

import itertools
from collections import defaultdict

from app.modules.corpus.service import as_evidence
from app.modules.documents.sandbox import run_engine

QUOTED = {"objectives": ("question", "asks"), "limitations": ("limitation", "reports_limitation"),
          "future_work": ("opportunity", "suggests")}


def records(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        p = r["profile"] or {}
        out.append({
            "id": r["id"], "title": r["title"] or r["file"] or "Untitled", "doi": r["doi"], "year": r["year"],
            "authors": r["authors"], "container": r["container"], "source": r["source"],
            "topics": list(dict.fromkeys([*(p.get("topics") or []), *(t.lower() for t in r["tags"])])),
            "methods": p.get("method") or [], "datasets": [{"name": d} for d in p.get("data") or []],
            "findings": [{"text": f["text"], "id": f"{r['id']}#{n}", **({"page": f["page"]} if f.get("page") else {}),
                          **({"outcome": f["about"], "direction": f["direction"]} if f.get("direction") else {})}
                         for n, f in enumerate(p.get("findings") or [], 1)],
        })
    return out


async def build(rows: list[dict], question: str = "", cite=None) -> dict:
    """Returns nodes, relations, analysis and notes. ``cite`` adds citation links from OpenAlex to the engine's graph."""
    recs = records(rows)
    g = (await run_engine("graph", {"records": recs}, timeout=300)).result["graph"]
    notes = list(g.get("notes") or [])
    if cite:
        notes.append(await cite(g))
    analysis = (await run_engine("graph_views", {"graph": g}, timeout=300)).result["analysis"]
    by_ref = {}
    for r in rows:
        by_ref[r["id"]] = r
        if r["doi"]:
            by_ref[r["doi"].lower()] = r
    nodes = {n["id"]: {"key": n["id"], "type": n["type"], "label": n["label"], "year": n.get("year"),
                       "data": {k: v for k, v in n.items() if k not in ("id", "type", "label", "year", "references")}}
             for n in g["nodes"]}
    paper_key = {}
    for n in g["nodes"]:
        if n["type"] == "paper":
            row = by_ref.get(n.get("record_id") or "") or by_ref.get((n.get("doi") or "").lower())
            if row:
                paper_key[row["id"]] = n["id"]
                nodes[n["id"]]["data"] |= {"item_id": row["id"], "document_id": row["document_id"],
                                          "paper_id": row["paper_id"], "retracted": row["retracted"],
                                          "read_from": (row["profile"] or {}).get("basis")}
    relations = []

    def link(a, b, type, standing, origin, source="", page=None, quote=None, basis=None):
        if a != b:
            relations.append({"from": a, "to": b, "type": type, "standing": standing, "origin": origin,
                              "source": str(source)[:600], "page": None if page is None else str(page)[:20],
                              "quote": quote, "basis": basis})

    def reading(row):
        p = (row or {}).get("profile") or {}
        return "reader" if p.get("checked_by") else p.get("origin", "draft")

    for e in g["edges"]:
        row = by_ref.get(str(e["source"]).lower())
        if e["origin"] in ("metadata", "service"):
            link(e["from"], e["to"], e["type"], "evidenced", e["origin"], e["source"], e.get("page"))
            continue
        origin = reading(row)
        if e["type"] == "reports":  # the finding is a passage of the paper itself
            link(e["from"], e["to"], "reports", "evidenced", origin, e["source"], e.get("page"), nodes[e["to"]]["label"])
        elif origin == "reader":
            link(e["from"], e["to"], e["type"], "evidenced", origin, e["source"], basis=f"Checked by {row['profile']['checked_by']}")
        else:
            how = "Read by AI" if origin == "ai" else "Found by a word pattern"
            link(e["from"], e["to"], e["type"], "inferred", origin, e["source"], basis=f"{how}; no reader has checked it against the paper.")

    for r in rows:
        home = paper_key.get(r["id"])
        for field, (kind, rel) in QUOTED.items():
            for n, x in enumerate((r["profile"] or {}).get(field) or [], 1):
                key = f"{kind}:{r['id']}:{n}"
                if home:
                    nodes[key] = {"key": key, "type": kind, "label": x["text"][:400], "year": r["year"], "data": {}}
                    link(home, key, rel, "evidenced", reading(r), r["doi"] or r["id"], x.get("page"), x["text"])

    read = [r for r in rows if r["profile"]]
    if len(read) >= 2:
        gaps = (await run_engine("coded_gaps", {"evidence": as_evidence(read, question)})).result["analysis"]["gaps"]
        for gap in gaps:
            if gap["kind"] == "contradiction":
                continue  # shown as links between the findings
            key = f"gap:{gap['id']}"[:600]
            nodes[key] = {"key": key, "type": "gap", "label": gap["statement"], "year": None,
                          "data": {"kind": gap["kind"], "grade": gap["confidence"]["level"]}}
            for s in gap["supporting"]:
                if s["study"] in paper_key:
                    link(paper_key[s["study"]], key, "points_to_gap", "inferred", "computed", s["doi"] or s["study"],
                         s["page"], s["quote"], f"Grouped by rule: {s['why']}. A gap is a question until a search supports it.")

    # Findings about one relationship: agreement and possible contradiction are readings, never facts.
    about = defaultdict(list)
    for r in read:
        for n, f in enumerate(r["profile"].get("findings") or [], 1):
            if f.get("about") and f.get("direction") and r["id"] in paper_key:
                about[f["about"]].append((r["id"], f["direction"], f"{paper_key[r['id']].split(':', 1)[1]}#{r['id']}#{n}"))
    for name, xs in about.items():
        for (r1, d1, a), (r2, d2, b) in itertools.islice(itertools.combinations(xs, 2), 60):
            a, b = f"finding:{a}", f"finding:{b}"
            if r1 == r2 or a not in nodes or b not in nodes or "mixed" in (d1, d2):
                continue
            if d1 == d2:
                link(a, b, "agrees_with", "inferred", "computed", basis=f"Both report '{name}' as {d1}.")
            else:
                link(a, b, "may_contradict", "inferred", "computed",
                     basis=f"'{name}' is {d1} in one and {d2} in the other. Compare population, measure and design first.")

    pairs = analysis.get("coupling", {}).get("pairs") or []
    for p in pairs:
        if p["a"]["id"] in nodes and p["b"]["id"] in nodes:
            link(p["a"]["id"], p["b"]["id"], "shares_references", "inferred", "computed",
                 basis=f"They cite {p['shared']} of the same works.")

    degree = defaultdict(int)
    for e in relations:
        degree[e["from"]] += 1
        degree[e["to"]] += 1
    place = (await run_engine("graph_layout", {"ids": list(nodes), "links": [[e["from"], e["to"]] for e in relations]},
                              timeout=300)).result["positions"]
    for k, n in nodes.items():
        n["degree"], (n["x"], n["y"]) = degree[k], place[k]
        n["key"] = k[:600]
    return {"nodes": list(nodes.values()), "relations": relations, "analysis": analysis, "notes": notes}
