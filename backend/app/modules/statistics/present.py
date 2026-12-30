"""Arrange an engine result for reading: tables, plain-language interpretation, assumptions, limitations and reproducibility.

Only numbers from the result are shown. Nothing here computes a statistic.
"""  # noqa: E501

from __future__ import annotations

LABELS = {
    "p": "p",
    "b": "B",
    "se": "SE",
    "t": "t",
    "z": "z",
    "ci": "CI",
    "vif": "VIF",
    "df": "df",
    "n": "n",
    "sd": "SD",
    "q1": "Q1",
    "q3": "Q3",
    "or_ci": "OR CI",
    "hr_ci": "HR CI",
    "i2": "I²",
    "tau2": "τ²",
    "kmo": "KMO",
    "p_holm": "p (Holm)",
    "p_tukey": "p (Tukey)",
    "p_bonferroni": "p (Bonferroni)",
    "aic": "AIC",
    "bic": "BIC",
    "icc": "ICC",
    "chi2": "χ²",
    "r": "r",
    "r_squared": "R²",
    "adjusted_r_squared": "Adjusted R²",
    "missing_pct": "Missing %",
}
HIDDEN = {
    "test",
    "p_text",
    "advice",
    "assumptions",
    "provenance",
    "alpha",
    "confidence_level",
    "seed",
    "note",
    "notes",
    "reading",
    "columns",
    "privacy_flags",
}
TABLES = {
    "coefficients": "Coefficients",
    "descriptives": "Descriptive statistics",
    "post_hoc_tukey": "Tukey comparisons",
    "pairwise_mann_whitney": "Pairwise comparisons",
    "pairwise": "Pairwise comparisons",
    "terms": "Model terms",
    "pairs": "Correlations",
    "items": "Items",
    "studies": "Studies",
    "forecast": "Forecast",
    "parameters": "Parameters",
    "paths": "Paths",
    "effects": "Effects",
    "forms": "Intraclass correlations",
    "observed": "Observed counts",
    "curves": "Survival",
}
MAX_ROWS = 500


def label(key: str) -> str:
    return LABELS.get(key, key.replace("_", " ")[:1].upper() + key.replace("_", " ")[1:])


def _interval(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and all(x is None or isinstance(x, int | float) for x in v)


def _flat(row: dict) -> dict:
    """One level of cells. Intervals become two columns."""
    out = {}
    for k, v in row.items():
        if _interval(v) and ("ci" in k.split("_") or k in ("interval", "credible_interval")):
            out[f"{label(k)} low"], out[f"{label(k)} high"] = v
        elif isinstance(v, dict):
            out |= {f"{label(k)}: {a}": b for a, b in _flat(v).items()}
        elif isinstance(v, list):
            out[label(k)] = "; ".join(f"{x:.4g}" if isinstance(x, float) else str(x) for x in v)
        else:
            out[label(k)] = v
    return out


def _table(caption: str, rows: list[dict]) -> dict:
    flat = [_flat(r) for r in rows[:MAX_ROWS]]
    cols = list(dict.fromkeys(k for r in flat for k in r))
    return {
        "caption": caption,
        "columns": cols,
        "rows": [[r.get(c) for c in cols] for r in flat],
        "rows_total": len(rows),
    }


def tables(res: dict) -> list[dict]:
    out, main = [], []
    if "privacy_flags" in res:  # a profile of the columns
        out.append(_table("Columns", [{k: v for k, v in c.items() if k != "levels"} for c in res["columns"]]))
        out += [
            _table(f"Values of {c['column']}", [{"value": k, "count": n} for k, n in c["levels"].items()])
            for c in res["columns"]
            if c.get("levels")
        ][:12]
        if res["privacy_flags"]:
            out.append(_table("Possible personal data", res["privacy_flags"]))
    for k, v in res.items():
        if k in HIDDEN or v in (None, [], {}):
            continue
        if k == "curves":
            out.append(
                _table(
                    "Survival by group",
                    [
                        {"group": g, **{x: c[x] for x in ("n", "events", "median", "median_ci", "last_time")}}
                        for g, c in v.items()
                    ],
                )
            )
            out += [_table(f"Survival table: {g}", c["table"]) for g, c in v.items()]
        elif isinstance(v, list) and all(isinstance(r, dict) for r in v):
            out.append(_table(TABLES.get(k, label(k)), v))
        elif isinstance(v, dict) and all(isinstance(r, dict) for r in v.values()):
            head = "group" if k == "descriptives" else "name"
            out.append(_table(TABLES.get(k, label(k)), [{head: g, **r} for g, r in v.items()]))
        elif isinstance(v, dict):
            for a, b in _flat(v).items():
                main.append([a if k in ("statistic", "estimate") else f"{label(k)}: {a}", b])
        elif _interval(v):
            main += (
                [[f"{label(k)} low", v[0]], [f"{label(k)} high", v[1]]]
                if k != "df"
                else [["df", "; ".join(f"{x:g}" for x in v)]]
            )
        elif isinstance(v, list):
            main.append([label(k), "; ".join(f"{x:.4g}" if isinstance(x, float) else str(x) for x in v)])
        else:
            main.append([label(k), v])
    first = (
        [{"caption": "Main result", "columns": ["Quantity", "Value"], "rows": main, "rows_total": len(main)}]
        if main
        else []
    )
    return first + out


def _p(p) -> str:
    return (
        "p could not be computed"
        if p is None
        else "p < .001"
        if p < 0.001
        else "p = " + f"{p:.3f}".lstrip("0")
    )


def _n(v) -> str:
    return "not available" if v is None else f"{v:.3g}" if abs(v) < 1000 else f"{v:,.0f}"


def _ci(ci, level) -> str:
    return f"{level:.0%} interval {_n(ci[0])} to {_n(ci[1])}" if ci and None not in ci else ""


def _verdict(p, alpha, yes: str, no: str) -> str:
    if p is None:
        return "The p-value could not be computed, so no conclusion can be drawn."
    return (
        f"{yes} ({_p(p)}, below the chosen level of {alpha:g})."
        if p < alpha
        else f"{no} ({_p(p)}, not below the chosen level of {alpha:g}). This is not evidence that there is no effect."  # noqa: E501
    )


def interpretation(test: str, res: dict, params: dict) -> list[str]:
    a, level = res.get("alpha", 0.05), res.get("confidence_level", 0.95)
    out: list[str] = []
    if test == "descriptives":
        return [
            f"The table describes {res['n']} row(s), of which {res['complete_rows']} have no missing value. It describes this dataset only and tests nothing."  # noqa: E501
        ]
    if test == "correlation_matrix":
        hit = [x for x in res["pairs"] if x["p_holm"] is not None and x["p_holm"] < a]
        return [
            f"{len(hit)} of {len(res['pairs'])} pairs are related after correction for the number of pairs, at the level {a:g}."  # noqa: E501
        ] + [f"{x['x']} and {x['y']}: r = {_n(x['r'])}, corrected {_p(x['p_holm'])}." for x in hit[:10]]
    if test == "meta_analysis":
        q = res["pooled"]
        back = q.get("back_transformed") or {"estimate": q["estimate"], "ci": q["ci"]}
        out.append(
            f"Across {res['k']} studies the pooled estimate is {_n(back['estimate'])} ({_ci(back['ci'], level)})."  # noqa: E501
        )
        out.append(
            _verdict(
                q["p"],
                a,
                "The pooled effect differs from no effect",
                "The pooled effect does not differ clearly from no effect",
            )
        )
        h = res["heterogeneity"]
        if h.get("i2") is not None:
            out.append(f"About {h['i2']:.0f}% of the variation between studies is beyond chance (I²).")
        return out
    if test in ("shapiro", "levene"):
        what = "a normal distribution" if test == "shapiro" else "equal spread in the groups"
        return [
            _verdict(
                res.get("p"), a, f"The data depart from {what}", f"No clear departure from {what} was found"
            ).replace("no effect", "a departure")
        ]
    if test == "stationarity":
        return [res["reading"]]
    if test == "reliability":
        s = res["statistic"]
        return [
            f"Cronbach's alpha is {_n(s['alpha'])} ({_ci(res['ci'], level)})"
            + (f" and omega total is {_n(s['omega_total'])}." if s.get("omega_total") is not None else "."),
            "What is high enough depends on the use of the scale. State the threshold and its source.",
        ]
    if test == "bayes_t":
        return [f"The Bayes factor for a difference is {_n(res['bayes_factor_10'])}. {res['reading']}"]
    if test == "icc":
        return [
            f"{f.get('form') or f.get('name') or 'ICC'}: {_n(next((f[k] for k in ('icc', 'value', 'estimate') if k in f), None))}."  # noqa: E501
            for f in res["forms"]
        ] + ["Report the form that fits how the raters were chosen and how the ratings will be used."]
    if test == "efa":
        return [
            f"The solution has {res['factors']} factor(s). The name of a factor is the researcher's reading of its items.",  # noqa: E501
            "Confirm the structure in a new sample.",
        ]
    if test == "sem" and res.get("p") is not None:
        out.append(
            _verdict(
                res["p"],
                a,
                "The model does not reproduce the data exactly",
                "The model is not rejected by the chi-square test",
            ).replace(" This is not evidence that there is no effect.", " Other models may fit as well.")
        )
    elif res.get("p") is not None:
        out.append(
            _verdict(
                res["p"],
                a,
                "The result is statistically significant",
                "The result is not statistically significant",
            )
        )
    if (e := res.get("estimate")) and e.get("ci"):
        name = "mean_difference" if "mean_difference" in e else "difference"
        out.append(
            f"The estimated difference{' (' + res['comparison'] + ')' if res.get('comparison') else ''} is {_n(e.get(name))} ({_ci(e['ci'], level)})."  # noqa: E501
        )
    if test in ("pearson", "spearman"):
        r = next(iter(res["statistic"].values()))
        out.append(
            f"The association is {'positive' if r > 0 else 'negative' if r < 0 else 'zero'} ({_n(r)}{', ' + _ci(res.get('ci'), level) if res.get('ci') else ''})."  # noqa: E501
        )
    for k, v in (res.get("effect_size") or {}).items():
        if isinstance(v, int | float):
            out.append(
                f"Effect size, {label(k).lower()}: {_n(v)}. Judge its importance against earlier work in your field."  # noqa: E501
            )
            break
    if (m := res.get("model")) and isinstance(m, dict) and "p" in m:
        out.append(
            _verdict(
                m["p"],
                a,
                "The model as a whole explains more than chance",
                "The model as a whole does not explain clearly more than chance",
            )
        )
    if res.get("r_squared") is not None and isinstance(res["r_squared"], float):
        out.append(f"The model accounts for {res['r_squared']:.0%} of the variance in this sample.")
    for t in (res.get("terms") or [])[:12]:
        out.append(
            f"{t['term']}: "
            + _verdict(t["p"], a, "significant", "not significant").replace(
                " This is not evidence that there is no effect.", ""
            )
        )
    for c in (res.get("coefficients") or [])[:12]:
        if str(c.get("term", "")).lower() in ("intercept", "const", "sigma2") or c.get("p") is None:
            continue
        kind, est, ci = (
            ("odds ratio", c["odds_ratio"], c.get("or_ci"))
            if "odds_ratio" in c
            else ("hazard ratio", c["hazard_ratio"], c.get("hr_ci"))
            if "hazard_ratio" in c
            else ("B", c.get("b"), c.get("ci"))
        )
        out.append(
            f"{c['term']}: {kind} = {_n(est)} ({_ci(ci, level)}), {_p(c['p'])}, holding the other terms constant."  # noqa: E501
        )
    for i in res.get("indirect") or []:
        lo, hi = i["ci"]
        out.append(
            f"Indirect path through {i['through']}: {_n(i['estimate'])} ({_ci(i['ci'], level)}). "
            + (
                "The interval leaves out zero."
                if lo * hi > 0
                else "The interval includes zero, so no indirect effect was shown."
            )
            + " Mediation needs a design that supports the order of the variables."
        )
    if test == "bayes_proportion":
        out += [
            f"{g}: the share is {_n(x['posterior_mean'])} ({level:.0%} credible interval {_n(x['credible_interval'][0])} to {_n(x['credible_interval'][1])}) under the stated prior."  # noqa: E501
            for g, x in res["groups"].items()
        ]
    if test == "kaplan_meier":
        out += [
            f"{g}: median survival "
            + (f"{_n(c['median'])}." if c["median"] is not None else "was not reached.")
            for g, c in res["curves"].items()
        ]
    return out or ["See the tables. This analysis gives estimates and no single test."]


def _assumption(a: dict) -> dict:
    p = a.get("p")
    where = a.get("group") or a.get("on") or a.get("term")
    state = "not_testable" if p is None else "questionable" if p < 0.05 else "no_problem_found"
    if a.get("test") == "Expected counts":
        state = "questionable" if a["share_below_5"] > 0.2 or a["min_expected"] < 1 else "no_problem_found"
    return {
        "check": a.get("test") or a.get("name") or "Check",
        "applies_to": where,
        "state": state,
        "values": {k: v for k, v in a.items() if k not in ("test", "group", "on", "term")},
    }


GENERAL = [
    "Statistical significance does not show that an effect is large, important or causal.",
    "The result holds only as far as the sample, the measurements and the design allow.",
]


def present(test: str, res: dict, params: dict, code: dict) -> dict:
    prov = res.get("provenance") or {}
    return {
        "tables": tables(res),
        "interpretation": interpretation(test, res, params),
        "assumptions": [_assumption(a) for a in res.get("assumptions") or []],
        "assumptions_note": None
        if res.get("assumptions")
        else "The software ran no assumption check for this analysis. Judge the assumptions from the design and the data.",  # noqa: E501
        "limitations": list(dict.fromkeys([*(res.get("advice") or []), *GENERAL])),
        "reproducibility": {
            **{
                k: prov.get(k)
                for k in ("dataset", "dataset_sha256", "rows", "columns", "computed_at", "python", "packages")
            },
            "test": test,
            "params": params,
            "alpha": res.get("alpha"),
            "seed": res.get("seed", params.get("seed")),
            "engine": "PhD Research Intelligence",
            "code": code,
        },
    }
