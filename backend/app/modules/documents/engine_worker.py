"""The limited process that runs the research engine on user files. Started by sandbox.py; imports nothing of the application.

Reads one job from stdin and writes reply.json. Input files are in in/, files to keep go to out/.
"""  # noqa: E501

import json
import math
import re
import sys
from pathlib import Path

IN, OUT = Path("in"), Path("out")


def limits(memory_mb, cpu_s):
    try:
        import resource
    except ImportError:  # Windows, development only
        return
    resource.setrlimit(resource.RLIMIT_AS, (memory_mb * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (300 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


# ---------- documents


def extract(file, ocr="auto", lang="eng", max_text=4_000_000):
    from phdri.common import PhdriError
    from phdri.documents import full_text, load

    d = load(IN / file, ocr=ocr, lang=lang, tables=False)
    if d["type"] == "pdf":
        from phdri.documents import pdf_tables

        try:
            d["tables"] = pdf_tables(IN / file)
        except (PhdriError, Exception) as exc:  # a table that cannot be read must not cost the text
            d["warnings"].append(f"Tables could not be read ({type(exc).__name__}).")
    text = full_text(d)
    if len(text) > max_text:
        d["warnings"].append(f"The text was cut to its first {max_text:,} characters.")
        left, pages = max_text, []
        for pg in d["pages"]:
            pages.append({**pg, "text": pg["text"][:left]})
            left -= len(pages[-1]["text"]) + 1
            if left <= 0:
                break
        d["pages"], text = pages, text[:max_text]
    return {
        **{k: d[k] for k in ("sha256", "type", "metadata", "pages", "tables", "warnings", "injection_flags")},
        "text": text,
    }


def paper(file, ocr="auto", lang="eng"):
    from phdri.papers import analyse

    return analyse(IN / file, ocr=ocr, lang=lang)


def dataset(file, sheet=None):
    from phdri import datasets

    out = {"profile": datasets.profile(IN / file, sheet=sheet)}
    if any(c["missing"] for c in out["profile"]["columns"]):
        out["missingness"] = datasets.missing(IN / file, sheet=sheet)
    return out


def compare(files):
    from phdri.papers import compare as c

    return c([IN / f for f in files])


def diff(files):
    """Changed passages between two versions of a text."""
    import difflib

    from phdri.common import similarity
    from phdri.documents import full_text, load
    from phdri.papers import split_sentences

    a, b = (split_sentences(full_text(load(IN / f))) for f in files)
    changes = []
    for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():  # noqa: E741
        if tag != "equal":
            changes.append(
                {
                    "kind": {"replace": "changed", "delete": "removed", "insert": "added"}[tag],
                    "before": " ".join(a[i:j])[:4000],
                    "after": " ".join(b[k:l])[:4000],
                }
            )
    return {
        "changes": changes[:500],
        "changes_total": len(changes),
        "sentences": [len(a), len(b)],
        "similarity": similarity(" ".join(a)[:20000], " ".join(b)[:20000]) if a and b else 0.0,
        "note": "Sentences are compared word for word. Similarity is measured on the first 20,000 characters and is not a plagiarism score.",  # noqa: E501
    }


# ---------- literature


def matrix(records=None, rows=None, fmt="xlsx"):
    from phdri import litreview, papers
    from phdri.writer import table, write

    rows = [*(papers.matrix_rows(records) if records else []), *(rows or [])]
    if fmt == "docx":
        write(
            ["# Literature matrix", "", *table(rows, list(dict.fromkeys(k for r in rows for k in r)))],
            OUT / "matrix.docx",
        )
    elif fmt != "json":
        litreview.write_matrix(rows, OUT / f"matrix.{fmt}")
    return {"rows": rows}


def gaps(question="", expected=None, search_log=None, coding=None):
    from phdri import gapengine

    data = gapengine.extract(IN)["evidence"]
    data |= {"question": question, "expected": expected or {}, "search_log": search_log or []}
    for s in data["studies"]:
        for k, v in ((coding or {}).get(s["file"]) or {}).items():
            s[k] = v
        s.pop("theory_mentions", None) if not s.get("theory_mentions") else None
    return {"analysis": gapengine.analyse(data), "evidence": data}


def study(file):
    """The coding sheet of one paper, with the structured record behind it."""
    from phdri import gapengine, papers
    from phdri.documents import load

    d = gapengine.extract(IN)["evidence"]["studies"][0]
    r = papers.analyse(IN / file)
    head = "\n".join(p["text"] for p in load(IN / file)["pages"][:2])
    m = re.search(
        r"(?im)^\W*key\s?words?(?: and phrases)?\W*[:\u2014.-]?\s*"
        r"(.{3,600}(?:\n(?![A-Z0-9 .]{0,6}(?:introduction|abstract)\b).{3,300}){0,2})",
        head,
    )
    words = [w.strip(" .\n") for w in re.split(r"[;,\u00b7\u2022|]", m[1].replace("\n", " "))] if m else []
    keep = ("abstract", "designs", "sample_sizes", "datasets", "data_links", "contributions", "warnings", "not_found")
    return {"study": d, "record": {k: r[k] for k in keep}, "keywords": [w for w in words if 2 < len(w) < 60][:12]}


def imported(file):
    """References from a BibTeX, RIS or PubMed file."""
    from phdri.sysreview import parse_records

    records, warnings = parse_records(IN / file)
    return {"records": records, "warnings": warnings}


def graph(records, relations=None):
    """The engine's knowledge graph of these records, with its groups, central nodes and contradictions."""
    from phdri import kgraph as k

    (IN / "records.json").write_text(json.dumps({"records": records, "relations": relations or []}), encoding="utf-8")
    g = k.build([IN / "records.json"])["graph"]
    return {"graph": g, "analysis": graph_views(g)["analysis"]}


def graph_views(graph):
    from phdri import kgraph as k
    from phdri.common import PhdriError

    def tried(fn, *a, **kw):
        try:
            return fn(graph, *a, **kw)
        except PhdriError as exc:
            return {"unavailable": exc.as_dict()["message"]}

    return {
        "analysis": {
            "summary": k.stats(graph),
            "communities": tried(k.communities, seed=1),
            "central": {t: tried(k.central, type=t, top=8) for t in ("paper", "topic", "method", "dataset")},
            "shared_methods": tried(k.shared, "method"),
            "shared_datasets": tried(k.shared, "dataset"),
            "coupling": tried(k.related, "coupling"),
            "contradictions": k.contradictions(graph),
            "themes": tried(k.themes, "topic"),
        }
    }


def graph_layout(ids, links):
    """Places for the nodes: each connected part is laid out on its own and the parts are set in rows."""
    import networkx as nx

    g = nx.Graph()
    g.add_nodes_from(ids)
    g.add_edges_from(links)
    pos, x0, y0, row = {}, 0.0, 0.0, 0.0
    parts = sorted(nx.connected_components(g), key=lambda c: (-len(c), min(c)))
    wide = max(2.0, len(ids) ** 0.5 * 1.6)
    for c in parts:
        size = len(c) ** 0.5
        if x0 and x0 + size > wide:
            x0, y0, row = 0.0, y0 + row + 0.7, 0.0
        q = (
            nx.spring_layout(nx.Graph(g.subgraph(sorted(c))), seed=1, iterations=80, k=1.6 / size)
            if len(c) > 1
            else {next(iter(c)): (0, 0)}
        )
        for i, (a, b) in q.items():
            pos[i] = [round(x0 + size * (float(a) + 1) / 2, 4), round(y0 + size * (float(b) + 1) / 2, 4)]
        x0, row = x0 + size + 0.7, max(row, size)
    return {"positions": pos}


def graph_export(graph, fmt):
    from phdri import kgraph as k

    k.export(graph, OUT / f"knowledge-graph.{fmt}")
    return {}


def coded_gaps(evidence, fmt=None):
    """Gaps in coded studies; with fmt, the engine's written report as well."""
    from phdri import gapengine

    analysis = gapengine.analyse(evidence)
    if fmt:
        gapengine.report(analysis, OUT / f"gap-report.{fmt}")
    return {"analysis": analysis, "contradictions": gapengine.contradictions(evidence)}


def references(action, bibtex=None, items=None, style="apa", text=""):
    from phdri import citations as c

    warnings = []
    if bibtex:
        items, warnings = c.parse_bibtex(bibtex)
    refs = c.as_records(items or [])
    if action == "parse":
        return {"references": refs, "warnings": warnings}
    if action == "format":
        return {**c.format_bibliography(refs, style), "warnings": warnings}
    if action == "ris":
        from phdri.sysreview import _ris

        flat = [
            {
                "id": r["id"],
                "title": r["title"],
                "authors": [", ".join(filter(None, [a.get("family"), a.get("given")])) for a in r["authors"]],
                "year": r["year"],
                "journal": r["container"],
                "keywords": [],
                "abstract": None,
                **{k: r[k] for k in ("volume", "issue", "pages", "doi", "url")},
            }
            for r in refs
        ]
        return {"text": "\r\n".join(_ris(r, None) for r in flat)}
    return {
        "check": c.check_citations(text, refs),
        "duplicates": c.find_duplicates(refs),
        "warnings": warnings,
    }


def bibliometrics(papers):
    from phdri import biblio

    (IN / "papers.json").write_text(json.dumps(papers), encoding="utf-8")
    d = biblio.load([IN / "papers.json"])
    return biblio.overview(d)


# ---------- statistics


def _forest(rows, log=False):
    est, ci = (
        ("hazard_ratio", "hr_ci")
        if rows and "hazard_ratio" in rows[0]
        else ("odds_ratio", "or_ci")
        if rows and "odds_ratio" in rows[0]
        else ("b", "ci")
    )
    rows = [
        r
        for r in rows
        if r.get("term", "").lower() not in ("intercept", "const", "sigma2")
        and r.get(est) is not None
        and r.get(ci)
        and None not in r[ci]
        and all(math.isfinite(x) for x in [r[est], *r[ci]])
    ]
    if not rows:
        return None
    return {
        "kind": "forest",
        "data": {
            "term": [r["term"] for r in rows],
            "estimate": [r[est] for r in rows],
            "low": [r[ci][0] for r in rows],
            "high": [r[ci][1] for r in rows],
        },
        "label": "term",
        "estimate": "estimate",
        "low": "low",
        "high": "high",
        "log_scale": est != "b",
        "xlabel": {
            "b": "Coefficient",
            "odds_ratio": "Odds ratio (log scale)",
            "hazard_ratio": "Hazard ratio (log scale)",
        }[est],
        "title": "Estimates with intervals",
    }


def _figures(test, p, res, df, source):
    """Which figures show this analysis. Every value comes from the data or the result."""
    d = {"data": source}
    if test in ("t_independent", "anova_oneway", "mann_whitney", "kruskal", "levene"):
        return [
            {
                "kind": "box",
                "x": p["group"],
                "y": p["outcome"],
                "title": f"{p['outcome']} by {p['group']}",
                **d,
            }
        ]
    if test == "anova_factorial":
        return [
            {
                "kind": "line" if False else "bar",
                "x": p["factors"][0],
                "group": p["factors"][1],
                "y": p["outcome"],
                "title": f"Mean {p['outcome']}",
                **d,
            }
        ]
    if test in ("t_paired", "wilcoxon", "friedman"):
        cols = p.get("columns") or [p["x"], p["y"]]
        part = df[cols].dropna()
        return [
            {
                "kind": "box",
                "x": "measure",
                "y": "value",
                "title": "Values by measure",
                "data": {
                    "measure": [str(c) for c in cols for _ in range(len(part))],
                    "value": [float(v) for c in cols for v in part[c]],
                },
            }
        ]
    if test in ("pearson", "spearman"):
        return [
            {
                "kind": "scatter",
                "x": p["x"],
                "y": p["y"],
                "fit": test == "pearson",
                "title": f"{p['y']} and {p['x']}",
                **d,
            }
        ]
    if test in ("chi_square", "fisher"):
        return [{"kind": "bar", "x": p["x"], "group": p["y"], "title": f"Counts of {p['y']} by {p['x']}", **d}]
    if test in ("t_one_sample", "shapiro"):
        return [{"kind": "histogram", "x": p["outcome"], "title": f"Distribution of {p['outcome']}", **d}]
    if test in ("linear_regression", "logistic_regression", "cox", "mixed", "moderation"):
        f = _forest(res.get("coefficients") or [])
        one = (
            [
                {
                    "kind": "scatter",
                    "x": p["predictors"][0],
                    "y": p["outcome"],
                    "fit": True,
                    "title": f"{p['outcome']} and {p['predictors'][0]}",
                    **d,
                }
            ]
            if test == "linear_regression" and len(p["predictors"]) == 1 and df[p["predictors"][0]].dtype.kind in "if"
            else []
        )
        return one + ([f] if f else [])
    if test in ("reliability", "efa", "correlation_matrix"):
        return (
            [{"kind": "heatmap", "columns": p.get("items") or p["columns"], "title": "Correlations", **d}]
            if len(p.get("items") or p["columns"]) <= 20
            else []
        )
    if test == "kaplan_meier":
        t, s, g = [], [], []
        for name, c in res["curves"].items():
            last, eps = 1.0, max(c["last_time"], 1e-9) * 1e-4
            pts = [(0.0, 1.0)]
            for r in c["table"]:
                pts += [(max(r["time"] - eps, 0.0), last), (r["time"], r["survival"])]
                last = r["survival"]
            pts.append((c["last_time"] + eps, last))
            for a, b in pts:
                t.append(a), s.append(b), g.append(name)
        many = len(res["curves"]) > 1
        return [
            {
                "kind": "line",
                "x": "time",
                "y": "survival",
                **({"group": "group"} if many else {}),
                "error": "none",
                "data": {"time": t, "survival": s, **({"group": g} if many else {})},
                "xlabel": p["time"],
                "ylabel": "Survival probability",
                "title": "Kaplan-Meier estimate",
            }
        ]
    if test in ("arima", "stationarity"):
        part = df.sort_values(p["time"]) if p.get("time") else df
        v = [float(x) for x in part[p["y"]].dropna()]
        t, k = list(range(1, len(v) + 1)), ["observed"] * len(v)
        for f in res.get("forecast") or []:
            t.append(len(part[p["y"]].dropna()) + f["step"]), v.append(f["mean"]), k.append("forecast")
        both = len(set(k)) > 1
        return [
            {
                "kind": "line",
                "x": "step",
                "y": "value",
                **({"group": "series"} if both else {}),
                "error": "none",
                "data": {"step": t, "value": v, **({"series": k} if both else {})},
                "xlabel": "Time step",
                "ylabel": p["y"],
                "title": p["y"],
            }
        ]
    if test == "descriptives":
        num = [c["column"] for c in res["columns"] if c["kind"] in ("numeric", "ordinal_or_count")][:4]
        return [{"kind": "histogram", "x": c, "title": f"Distribution of {c}", **d} for c in num]
    return []


def _matrix_of_correlations(df, columns, method, alpha):
    from phdri import stats
    from phdri.common import PhdriError

    if not 2 <= len(columns) <= 20 or method not in ("pearson", "spearman"):
        raise PhdriError("invalid_input", "Give 2 to 20 columns, and pearson or spearman as the method.")
    pairs = []
    for i, a in enumerate(columns):
        for b in columns[i + 1 :]:
            r = stats.run(method, {"x": a, "y": b}, data=df[[a, b]] if a in df and b in df else df, alpha=alpha)
            pairs.append(
                {
                    "x": a,
                    "y": b,
                    "r": next(iter(r["statistic"].values())),
                    "ci": r.get("ci"),
                    "p": r["p"],
                    "n": r["n"],
                }
            )
    for x, q in zip(pairs, stats._holm([x["p"] for x in pairs])):  # noqa: B905
        x["p_holm"] = q
    return {
        "test": f"Correlation matrix ({method})",
        "pairs": pairs,
        "assumptions": [],
        "alpha": alpha,
        "confidence_level": 1 - alpha,
        "advice": [
            "Each pair uses its own complete rows.",
            "p_holm is corrected for the number of pairs. Use it when all pairs were looked at.",
            "Correlation does not establish causation.",
        ],
    }


def statistics(test, params, file=None, data=None, sheet=None, alpha=0.05, charts=True):
    from phdri import datasets, meta, models, stats
    from phdri.common import PhdriError, need

    path, name = (IN / file, file) if file else (None, "data.csv")
    if test == "meta_analysis":
        allowed = {"measure", "model", "method", "hartung_knapp", "subgroup", "moderators"}
        if set(params) - allowed:
            raise PhdriError("invalid_input", f"meta_analysis takes {', '.join(sorted(allowed))}.")
        rows = (
            data
            if isinstance(data, list)
            else [dict(zip(data, v)) for v in zip(*data.values())]  # noqa: B905
            if data
            else None
        )
        res = {"test": "Meta-analysis", **meta.analyse(path, rows, alpha=alpha, **params)}
        code, figs = (
            {
                "r": meta.r_code(
                    params.get("measure", "GEN"),
                    name,
                    params.get("method", "REML"),
                    params.get("model", "random"),
                    params.get("hartung_knapp", True),
                )
            },
            [],
        )
        if charts:
            f = meta.figures(res, OUT / "figures")
            figs = [
                {"file": f"figures/{k}.png", "vector": f"figures/{k}.pdf", "caption": c}
                for k, c in f["captions"].items()
            ]
        return {"result": res, "code": code, "figures": figs, "chart_problems": []}
    df = datasets.load_data(path, sheet) if path else None
    if df is None:
        if not data:
            raise PhdriError(
                "no_data", "No dataset was supplied.", "Results are never invented: give a dataset or values."
            )
        try:
            df = need("pandas").DataFrame(data)
        except ValueError as exc:
            raise PhdriError("invalid_input", f"The data columns do not line up: {exc}") from exc
    if test == "descriptives":
        cols = params.get("columns") or list(df.columns)
        if set(params) - {"columns"} or [c for c in cols if c not in df.columns]:
            raise PhdriError("unknown_column", f"Columns: {list(df.columns)}")
        part = df[cols]
        res = {
            "test": "Descriptive statistics",
            "alpha": alpha,
            "n": len(df),
            "assumptions": [],
            "advice": [],
            **datasets.profile(df=part),
        }
        res["advice"] = res.pop("notes")
        if part.isna().any().any():
            res["missingness"] = datasets.missing(df=part)
        code = {
            "python": f"import pandas as pd\nd = pd.read_csv({name!r})\nprint(d[{cols!r}].describe(include='all'))",
            "r": f"d <- read.csv({json.dumps(name)}, check.names = FALSE)\nsummary(d)",
        }
    elif test == "correlation_matrix":
        if set(params) - {"columns", "method"} or not isinstance(params.get("columns"), list):
            raise PhdriError("invalid_input", "correlation_matrix takes columns[] and method.")
        res = _matrix_of_correlations(df, params["columns"], params.get("method", "pearson"), alpha)
        code = {
            "r": f"d <- read.csv({json.dumps(name)}, check.names = FALSE)\nprint(psych::corr.test(d[, c({', '.join(json.dumps(c) for c in params['columns'])})], method = '{params.get('method', 'pearson')}', adjust = 'holm'))"  # noqa: E501
        }
    elif test in stats.TESTS:
        res = stats.run(test, params, path=path, data=None if path else data, sheet=sheet, alpha=alpha)
        code = stats.equivalent_code
    elif test in models.MODELS:
        res = models.run(test, params, path=path, data=None if path else data, sheet=sheet, alpha=alpha)
        code = lambda t, p, n: {"r": models.r_code(t, p, n)}  # noqa: E731
    else:
        raise PhdriError("unknown_test", f"Unknown analysis '{test}'.")
    res["provenance"] = datasets.provenance(path, df, test=test, params=params)
    if callable(code):
        try:
            code = code(test, params, name)
        except PhdriError as exc:  # the analysis stands even when a column name does not fit into code
            code = {"note": exc.message}
    figs, problems = [], []
    if charts:
        from phdri import viz

        source = str(path) if path else data if isinstance(data, dict) else {c: df[c].tolist() for c in df.columns}
        try:
            specs = _figures(test, params, res, df, source)
        except Exception as exc:
            specs, problems = [], [f"No figure was drawn ({type(exc).__name__})."]
        for i, spec in enumerate(specs, 1):
            try:
                f = viz.render(
                    {
                        **spec,
                        **({"sheet": sheet} if sheet and spec.get("data") == str(path) else {}),
                        "name": f"figure_{i}",
                        "dpi": 200,
                    },
                    OUT / "figures",
                )
                figs.append(
                    {
                        "file": f"figures/figure_{i}.png",
                        "vector": f"figures/figure_{i}.pdf",
                        "caption": f["caption"],
                    }
                )
            except PhdriError as exc:
                problems.append(f"Figure {i} was not drawn: {exc.message}")
    return {"result": res, "code": code, "figures": figs, "chart_problems": problems}


def power(**kw):
    from phdri.stats import power as p

    return p(**kw)


def qualitative(action, state=None, args=None, files=None):
    """One step on a qualitative project whose record is kept in the database."""
    from phdri import qualitative as q
    from phdri.common import PhdriError

    steps = {
        "init": q.init,
        "codebook_set": q.codebook_set,
        "merge": q.merge_codes,
        "code": q.code,
        "review": q.review,
        "theme": q.theme,
        "memo": q.memo,
        "show": q.show,
        "status": q.status,
        "codebook": q.codebook,
        "trace": q.trace,
        "saturation": q.saturation,
        "content": q.content,
        "agreement": q.agreement,
        "import": q.import_transcripts,
    }
    folder = IN / "project"
    if state is not None:
        f = q._file(folder)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(state), encoding="utf-8")
    args = dict(args or {})
    if action == "import":
        args["files"] = [IN / f for f in files]
    try:
        res = steps[action](folder, **args)
    except (KeyError, TypeError) as exc:
        raise PhdriError("invalid_input", f"This step could not use its input: {exc}") from exc
    return {"result": res, "state": json.loads(q._file(folder).read_text(encoding="utf-8"))}


# ---------- reproducibility. Files are read here and never executed.


def data_versions(old, new, key=None, show_values=False):
    """What changed between two versions of a dataset."""
    from phdri import repro

    a, b = (repro.add_dataset(IN, IN / f)["dataset"]["id"] for f in (old, new))
    return repro.diff(IN, a, b, key=key or None, show_values=show_values)


def data_shape(file):
    from phdri.datasets import load_data

    df = load_data(IN / file)
    return {"rows": len(df), "columns": [str(c) for c in df.columns][:500]}


def code_scan(files):
    """Seeds, cell order and paths of one computer, read from the source text."""
    from phdri import repro

    out = repro.scan_seeds([IN / f for f in files])
    out["notebooks"] = [repro.notebook(IN / f) for f in files if f.lower().endswith(".ipynb")]
    return out


def repro_record(file):
    """The record that the plugin keeps on the researcher's own computer."""
    from phdri.common import read_json, validate

    return validate(read_json(IN / file), "repro")


# ---------- reports


def _pdf(markdown, title, images=None):
    import importlib.util

    spec = importlib.util.spec_from_file_location("nx_pdf", Path(__file__).resolve().parents[1] / "reports" / "pdf.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.render(markdown, title, OUT / "report.pdf", images or IN)


def report(spec, formats=("docx", "pdf")):
    """A report whose claims were checked against their sources by the engine."""
    from phdri import report as r

    spec = {
        **spec,
        "sections": [
            {**s, **({"figure": str((IN / s["figure"]).resolve())} if s.get("figure") else {})}
            for s in spec["sections"]
        ],
    }
    info = r.build(spec, OUT / "report.md")
    text = (OUT / "report.md").read_text(encoding="utf-8")
    if "docx" in formats:
        r.build(spec, OUT / "report.docx")
    problem = None
    if "pdf" in formats:
        problem = _try_pdf(text, spec["title"])
    (OUT / "report.md").write_text(text.replace(f"{IN.resolve()}/", ""), encoding="utf-8")  # no server paths
    return {
        "warnings": info["warnings"],
        "claims_used": info["claims_used"],
        "unused_claims": info["unused_claims"],
        "pdf_problem": problem,
    }


def _try_pdf(text, title):
    try:
        _pdf(text, title)
    except ValueError as exc:  # letters that the PDF fonts do not have
        return str(exc)
    return None


def document(markdown, title, formats=("docx", "pdf")):
    """Plain Markdown to Word and PDF."""
    from phdri.writer import write

    info = write(markdown, OUT / "report.docx") if "docx" in formats else {"to_complete": []}
    (OUT / "report.md").write_text(markdown, encoding="utf-8")
    return {
        "to_complete": info["to_complete"],
        "pdf_problem": _try_pdf(markdown, title) if "pdf" in formats else None,
    }


OPS = {
    f.__name__: f
    for f in (
        extract,
        paper,
        dataset,
        compare,
        diff,
        matrix,
        gaps,
        study,
        imported,
        graph,
        graph_views,
        graph_layout,
        graph_export,
        coded_gaps,
        references,
        bibliometrics,
        statistics,
        power,
        qualitative,
        data_versions,
        data_shape,
        code_scan,
        repro_record,
        report,
        document,
    )
}


def main():
    job = json.loads(sys.stdin.buffer.read())
    global IN, OUT
    IN, OUT = IN.resolve(), OUT.resolve()
    limits(job["memory_mb"], job["cpu_s"])
    sys.path += [str(Path(job["engine"]) / "scripts"), job["engine"]]
    from phdri.common import PhdriError, clean

    try:
        answer = {"result": clean(OPS[job["op"]](**job["args"]))}
    except PhdriError as exc:
        answer = {"error": exc.as_dict()}
    except MemoryError:
        answer = {
            "error": {
                "code": "too_large",
                "message": "This needs more memory than one job may use.",
                "hint": "Use a smaller file.",
            }
        }
    except (TypeError, KeyError, AttributeError, IndexError, ValueError, ArithmeticError) as exc:
        import traceback

        traceback.print_exc()
        answer = {
            "error": {
                "code": "unexpected_input",
                "message": f"The input could not be used ({type(exc).__name__}).",
                "hint": "Check the columns, options and file.",
            }
        }
    text = json.dumps(answer, ensure_ascii=True, default=str)
    # Paths of the temporary folder mean nothing to a reader
    Path("reply.json").write_text(
        text.replace(json.dumps(str(IN))[1:-1] + "/", "").replace(json.dumps(str(OUT))[1:-1] + "/", ""),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
