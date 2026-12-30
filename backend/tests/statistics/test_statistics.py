"""The engine's numbers are compared with scipy or statsmodels on the same data."""

import numpy as np
import pytest
from scipy import stats as st

from app.modules.statistics.catalogue import TESTS
from tests.documents import samples as s

URL = "/api/v1/statistics"
rng = np.random.default_rng(7)
N = 60
f = rng.normal(size=N)
DATA = {
    "arm": ["a", "b", "c"] * (N // 3),
    "half": ["x", "y"] * (N // 2),
    "score": f + rng.normal(size=N),
    "pre": f * 2 + 5,
    "post": f * 2 + 5.5 + rng.normal(size=N) * 0.4,
    "third": f + rng.normal(size=N),
    "time": rng.exponential(5, N),
    "event": rng.integers(0, 2, N),
    "day": list(range(1, N + 1)),
    "site": [f"s{i // 5}" for i in range(N)],
    **{f"i{k}": np.clip(np.round(3 + f + rng.normal(size=N) * 0.8), 1, 5) for k in range(1, 7)},
}
DATA = {k: [v.item() if hasattr(v, "item") else v for v in c] for k, c in DATA.items()}
CSV = "\n".join([",".join(DATA), *(",".join(map(str, r)) for r in zip(*DATA.values(), strict=True))]).encode()
STUDIES = [{"study": f"Study {i}", "yi": 0.2 + 0.05 * i, "vi": 0.02 + 0.005 * i} for i in range(6)]
ITEMS = [f"i{k}" for k in range(1, 7)]
CASES = {
    "descriptives": {},
    "correlation_matrix": {"columns": ["score", "pre", "third"]},
    "pearson": {"x": "score", "y": "pre"},
    "spearman": {"x": "score", "y": "pre"},
    "linear_regression": {"outcome": "score", "predictors": ["pre", "arm"]},
    "logistic_regression": {"outcome": "half", "predictors": ["score"]},
    "mixed": {"outcome": "score", "predictors": ["pre"], "group": "site"},
    "mediation": {"x": "pre", "mediators": ["third"], "y": "score", "boot": 500},
    "moderation": {"x": "pre", "moderator": "third", "y": "score"},
    "t_one_sample": {"outcome": "score"},
    "t_independent": {"outcome": "score", "group": "half"},
    "t_paired": {"x": "pre", "y": "post"},
    "mann_whitney": {"outcome": "score", "group": "half"},
    "wilcoxon": {"x": "pre", "y": "post"},
    "chi_square": {"x": "arm", "y": "event"},
    "fisher": {"x": "half", "y": "event"},
    "anova_oneway": {"outcome": "score", "group": "arm"},
    "anova_factorial": {"outcome": "score", "factors": ["arm", "half"]},
    "kruskal": {"outcome": "score", "group": "arm"},
    "friedman": {"columns": ["pre", "post", "third"]},
    "reliability": {"items": ITEMS, "boot": 300},
    "icc": {"raters": ["i1", "i2", "i3"]},
    "efa": {"items": ITEMS},
    "sem": {"model": "f =~ i1 + i2 + i3 + i4"},
    "arima": {"y": "score", "order": [1, 0, 0], "horizon": 3},
    "stationarity": {"y": "score"},
    "kaplan_meier": {"time": "time", "event": "event", "group": "half"},
    "cox": {"time": "time", "event": "event", "predictors": ["score"]},
    "meta_analysis": {"measure": "GEN"},
    "bayes_t": {"outcome": "score", "group": "half"},
    "bayes_proportion": {"outcome": "half", "success": "x"},
    "bayes_regression": {"outcome": "score", "predictors": ["pre"]},
    "shapiro": {"outcome": "score"},
    "levene": {"outcome": "score", "group": "arm"},
}
NO_FIGURE = {"icc", "sem", "mediation", "bayes_t", "bayes_proportion", "bayes_regression"}


def test_every_analysis_on_offer_is_tested():
    assert {t["id"] for t in TESTS} == set(CASES)


@pytest.mark.parametrize("test", CASES)
async def test_each_analysis_gives_a_full_report(make_client, test):
    c = await make_client()
    r = await c.post(
        f"{URL}/run",
        json={"test": test, "params": CASES[test], "data": STUDIES if test == "meta_analysis" else DATA},
    )
    assert r.status_code == 201, r.text
    out = r.json()["output"]
    assert out["tables"] and out["interpretation"] and out["limitations"] and out["chart_problems"] == []
    assert all(len(row) == len(t["columns"]) for t in out["tables"] for row in t["rows"])
    assert (
        out["reproducibility"]["code"]
        and out["reproducibility"]["dataset_sha256"]
        and out["reproducibility"]["packages" if test != "meta_analysis" else "computed_at"]
    )
    assert bool(r.json()["figures"]) == (test not in NO_FIGURE)
    assert "/tmp" not in r.text


async def test_numbers_match_scipy(make_client):
    c = await make_client()

    async def res(test):
        return (
            await c.post(f"{URL}/run", json={"test": test, "params": CASES[test], "data": DATA, "charts": False})
        ).json()["result"]

    score, half = np.array(DATA["score"]), np.array(DATA["half"])
    t = st.ttest_ind(score[half == "x"], score[half == "y"], equal_var=False)
    r = await res("t_independent")
    assert r["statistic"]["t"] == pytest.approx(t.statistic) and r["p"] == pytest.approx(t.pvalue)
    p = st.pearsonr(DATA["score"], DATA["pre"])
    r = await res("pearson")
    assert r["statistic"]["r"] == pytest.approx(p.statistic) and r["p"] == pytest.approx(p.pvalue)
    a = st.f_oneway(*(score[np.array(DATA["arm"]) == g] for g in "abc"))
    r = await res("anova_oneway")
    assert r["statistic"]["F"] == pytest.approx(a.statistic) and r["p"] == pytest.approx(a.pvalue)
    r = await res("linear_regression")
    import statsmodels.formula.api as smf

    m = smf.ols("score ~ pre + C(arm)", DATA).fit()
    assert {x["term"]: x["b"] for x in r["coefficients"]}["pre"] == pytest.approx(m.params["pre"]) and r[
        "r_squared"
    ] == pytest.approx(m.rsquared)


async def test_uploaded_dataset_figures_and_supervisor(make_client, session):
    c, sup, other = await make_client(), await make_client(role="supervisor"), await make_client()
    p = await s.project(session, c.user, sup.user)
    for name, data in (
        ("d.csv", CSV),
        ("d.xlsx", s.xlsx([list(DATA), *map(list, zip(*DATA.values(), strict=True))])),
    ):
        d = await s.upload(c, name, data, p.id)
        r = await c.post(
            f"{URL}/run", json={"test": "t_independent", "params": CASES["t_independent"], "document_id": d}
        )
        assert r.status_code == 201, r.text
        j = r.json()
        assert (
            j["project_id"] == str(p.id)
            and j["dataset_name"] == name
            and name in j["output"]["reproducibility"]["code"]["r"]
        )
        assert j["dataset_sha256"] == (await c.get(f"/api/v1/documents/{d}")).json()["sha256"]
        assert "group" not in j["output"]["chart_problems"] and len(j["figures"]) == 1
    for url, head in ((j["figures"][0]["png"], b"\x89PNG"), (j["figures"][0]["pdf"], b"%PDF")):
        assert (await c.get(url)).content.startswith(head)
        assert (await sup.get(url)).status_code == 200 and (await other.get(url)).status_code == 404
    i = j["id"]
    assert (await sup.delete(f"{URL}/runs/{i}")).status_code == 404 and (
        await sup.get(f"{URL}/runs", params={"project_id": str(p.id)})
    ).json()["total"] == 2
    for x in (
        other.get(f"{URL}/runs/{i}"),
        other.patch(f"{URL}/runs/{i}", json={"title": "x"}),
        other.delete(f"{URL}/runs/{i}"),
        other.get(f"{URL}/runs", params={"project_id": str(p.id)}),
        other.post(f"{URL}/run", json={"test": "shapiro", "params": {"outcome": "score"}, "document_id": d}),
        other.post(
            f"{URL}/run",
            json={"test": "shapiro", "params": {"outcome": "score"}, "data": DATA, "project_id": str(p.id)},
        ),
    ):
        assert (await x).status_code == 404
    assert (await other.get(f"{URL}/runs")).json()["total"] == 0


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"test": "nope", "data": DATA}, "unknown_test"),
        ({"test": "pearson", "params": {"x": "score", "y": "pre"}}, "no_data"),
        ({"test": "pearson", "params": {"x": "score"}, "data": DATA}, "invalid_input"),
        ({"test": "pearson", "params": {"x": "score", "y": "nope"}, "data": DATA}, "unknown_column"),
        ({"test": "pearson", "params": {"x": "score", "y": "arm"}, "data": DATA}, "not_numeric"),
        (
            {"test": "t_independent", "params": {"outcome": "score", "group": "arm"}, "data": DATA},
            "wrong_groups",
        ),
        ({"test": "t_one_sample", "params": {"outcome": "a"}, "data": {"a": [1, 1, 1, 1]}}, "no_variation"),
        ({"test": "reliability", "params": {"items": ITEMS, "boot": 10**9}, "data": DATA}, "invalid_input"),
    ],
)
async def test_problems_are_explained_and_nothing_is_saved(make_client, stored, body, code):
    c = await make_client()
    r = await c.post(f"{URL}/run", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == code, r.text
    assert (await c.get(f"{URL}/runs")).json()["total"] == 0 and stored() == []


async def test_not_significant_is_not_called_no_effect(make_client):
    c = await make_client()
    r = await c.post(
        f"{URL}/run",
        json={
            "test": "t_independent",
            "charts": False,
            "params": {"outcome": "y", "group": "g"},
            "data": {"g": ["a", "b"] * 10, "y": [1, 2, 3, 2, 1, 2, 3, 3, 1, 2, 2, 1, 3, 2, 1, 2, 3, 3, 2, 1]},
        },
    )
    text = " ".join(r.json()["output"]["interpretation"])
    assert "not statistically significant" in text and "not evidence that there is no effect" in text


async def test_sample_size(make_client):
    c = await make_client()
    r = await c.post(f"{URL}/power", json={"design": "t_independent", "options": {"effect": 0.5}})
    assert r.json()["n_per_group"] == 64  # Cohen (1988)


async def test_qualitative_coding(make_client, session):
    c, other = await make_client(), await make_client()
    q = (await c.post(f"{URL}/qualitative", json={"title": "Interviews", "approach": "thematic"})).json()["id"]
    d = await s.upload(
        c,
        "one.txt",
        b"Interviewer: How is remote work?\n\nMaya: I feel alone at home most days.\n\nInterviewer: And your team?\n\nMaya: My team calls me every morning.\n",  # noqa: E501
    )
    r = await c.post(f"{URL}/qualitative/{q}/transcripts", json={"document_ids": [d]})
    assert r.status_code == 201, r.text
    assert (
        await c.post(f"{URL}/qualitative/{q}/codes", json={"name": "isolation", "definition": "Being alone at work"})
    ).status_code == 201
    seg = (await c.get(f"{URL}/qualitative/{q}/transcripts/D1")).json()
    assert "alone" in str(seg)
    bad = await c.post(
        f"{URL}/qualitative/{q}/codings",
        json={"code": "isolation", "document": "D1", "segment": 2, "quote": "I feel lonely"},
    )
    assert bad.json()["error"]["code"] == "quote_not_found"
    r = await c.post(
        f"{URL}/qualitative/{q}/codings",
        json={"code": "isolation", "document": "D1", "segment": 2, "quote": "I feel alone at home"},
    )
    assert r.status_code == 201, r.text
    k = r.json()["coding"]
    assert k["coder"] == c.user.name
    r = (await c.get(f"{URL}/qualitative/{q}/codings", params={"document": "D1"})).json()
    assert r["total"] == 1 and r["items"][0]["id"] == k["id"] and r["items"][0]["status"] == "active"
    assert (await c.get(f"{URL}/qualitative/{q}/codings", params={"document": "D2"})).json()["total"] == 0
    r = await c.post(
        f"{URL}/qualitative/{q}/themes",
        json={"name": "Alone", "claim": "Remote staff feel alone.", "support": [k["id"]]},
    )
    assert r.json()["warnings"]
    t = (await c.get(f"{URL}/qualitative/{q}", params={"view": "trace"})).json()["data"]
    assert t["themes"][0]["support"][0]["quote"] == "I feel alone at home"
    n = (await c.post(f"{URL}/qualitative/{q}/content-analysis", json={"dictionary": {"alone": ["alone*"]}})).json()
    assert n["dictionary_totals"] == {"alone": 1}
    for x in (
        other.get(f"{URL}/qualitative/{q}"),
        other.delete(f"{URL}/qualitative/{q}"),
        other.post(f"{URL}/qualitative/{q}/codes", json={"name": "x", "definition": "y"}),
        other.post(f"{URL}/qualitative/{q}/transcripts", json={"document_ids": [d]}),
        other.get(f"{URL}/qualitative/{q}/transcripts/D1"),
        other.get(f"{URL}/qualitative/{q}/codings"),
        other.post(f"{URL}/qualitative/{q}/content-analysis", json={}),
        other.post(
            f"{URL}/qualitative/{q}/codings",
            json={"code": "isolation", "document": "D1", "segment": 2, "quote": "alone"},
        ),
    ):
        assert (await x).status_code == 404


async def test_subscription(make_client, premium_ids):
    c = await make_client(premium=False)
    assert (
        await c.post(f"{URL}/run", json={"test": "shapiro", "params": {"outcome": "score"}, "data": DATA})
    ).status_code == 402
    assert (await c.get(f"{URL}/tests")).json()["total"] == len(TESTS)
