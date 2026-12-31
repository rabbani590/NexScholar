"""Invented papers in the eight disciplines. Every name, number and finding is test data."""

from tests.documents.samples import upload

V = "/api/v1"
# discipline -> (topic, method sentence, unit, place, finding up, finding down)
FIELDS = {
    "engineering-technology": ("predictive maintenance", "A randomized experiment", "machines", "one factory", "bearing life"),
    "computer-science-ai": ("transfer learning", "A simulation experiment", "models", "one benchmark", "accuracy"),
    "medical-health": ("telehealth follow-up", "A randomized controlled trial", "patients", "one hospital", "adherence"),
    "life-sciences": ("soil microbiome", "A field experiment", "samples", "one region", "crop yield"),
    "physical-sciences": ("perovskite coatings", "A laboratory experiment", "samples", "one laboratory", "cell stability"),
    "social-sciences": ("remote work", "A cross-sectional survey", "participants", "one company", "burnout"),
    "management-commerce": ("servant leadership", "A cross-sectional questionnaire survey", "respondents", "one country", "staff turnover"),
    "arts-humanities": ("community archives", "A qualitative interview study", "interviews", "one city", "local memory"),
}


def paper(field: str, n: int = 1, up: bool = True, year: int = 2021) -> str:
    topic, method, unit, place, outcome = FIELDS[field]
    size = 40 + 10 * n
    said = f"We found that {topic} significantly {'increased' if up else 'reduced'} {outcome} in the main analysis."
    return f"""{topic.capitalize()} and {outcome}: study number {n}

Published {year}

Abstract
{method} with {size} {unit} examined {topic} and {outcome}. {said}

Keywords: {topic}; {outcome}; doctoral example

1. Introduction
The aim of this study is to examine how {topic} relates to {outcome}.

2. Methods
{method} was carried out with {size} {unit} in {place}.

3. Results
{said}

4. Limitations
The sample was small and limited to {place}, so the results may not generalize. Future research should use longitudinal designs and other countries.

References
Doe, J. (2020). Example title. Journal of Examples, 1(2), 3-4.
"""


async def collection(client, field="social-sciences", count=3, project_id=None, question="Does it work?"):
    """A collection with `count` uploaded papers; the last one reports the opposite direction."""
    r = await client.post(f"{V}/collections", json={"name": f"Set {field}", "question": question, "project_id": project_id and str(project_id)})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    docs = [await upload(client, f"{field}-{n}.txt", paper(field, n, up=n < count, year=2018 + n).encode(), project_id)
            for n in range(1, count + 1)]
    r = await client.post(f"{V}/collections/{cid}/items", json={"document_ids": docs})
    assert r.status_code == 200 and r.json()["added"] == count, r.text
    return cid, docs


async def read(client, cid, **kw):
    r = await client.post(f"{V}/collections/{cid}/read", json=kw)
    assert r.status_code == 202, r.text
    job = (await client.get(f"{V}/jobs/{r.json()['id']}")).json()
    assert job["status"] == "done", job
    return job


def coded(field, up=True, bad_quote=False):
    """What Claude answers when it codes paper()."""
    topic, method, unit, place, outcome = FIELDS[field]
    q = f"We found that {topic} significantly {'increased' if up else 'reduced'} {outcome} in the main analysis."
    return {
        "paper_type": "empirical_quantitative", "topics": [topic, outcome], "method": [method.lower().removeprefix("a ")],
        "population": [unit], "setting": [place], "theory": [], "data": ["example open data"], "application": [],
        "objectives": [{"quote": f"The aim of this study is to examine how {topic} relates to {outcome}."}],
        "findings": [{"quote": q, "about": f"{topic} > {outcome}", "direction": "positive" if up else "negative"}]
        + ([{"quote": "This sentence is not in the paper at all.", "about": None, "direction": None}] if bad_quote else []),
        "limitations": [{"quote": f"The sample was small and limited to {place}, so the results may not generalize."}],
        "future_work": [{"quote": "Future research should use longitudinal designs and other countries."}],
    }
