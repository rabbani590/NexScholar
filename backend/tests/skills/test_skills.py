import pytest

from app.modules.skills import catalog


def test_all_34_skills_and_8_disciplines():
    skills = catalog.skills()
    assert [s.number for s in skills] == list(range(1, 35)) and len(catalog.disciplines()) == 8
    grouped = [n for _, _, ns in catalog.CATEGORIES for n in ns]
    assert sorted(grouped) == list(range(1, 35))
    for s in skills:
        assert (
            s.summary
            and s.capabilities
            and s.inputs
            and s.main_output
            and s.outputs
            and s.example_prompts
            and s.templates
        ), s.id
        assert not any(
            "CLAUDE_PLUGIN_ROOT" in x for x in (*s.capabilities, *s.inputs, s.summary, s.main_output)
        ), s.id


@pytest.mark.parametrize("d", list(catalog.disciplines()))
def test_discipline_text(d):
    assert "methodologies" in catalog.discipline_text(d, [21, 30])


async def test_library_is_public(client):
    r = (await client.get("/api/v1/skills")).json()
    assert r["total"] == 34 and len(r["items"]) == 34 and len(r["categories"]) == 6
    assert (await client.get("/api/v1/skills", params={"q": "meta-analysis"})).json()["items"][0][
        "id"
    ] == "15-meta-analysis"
    assert (await client.get("/api/v1/skills", params={"category": "design"})).json()["total"] == 4
    one = (await client.get("/api/v1/skills/05-statistical-analysis")).json()
    assert one["name"] == "Statistical and Data Analysis" and one["available"] and len(one["templates"]) == 2
    t = await client.get(f"/api/v1/skills/{one['id']}/templates/{one['templates'][0]['id']}")
    assert t.json()["content"]
    for bad in (
        "/skills/99-none",
        "/skills/05-statistical-analysis/templates/..%2FSKILL.md",
        "/disciplines/none",
    ):
        assert (await client.get(f"/api/v1{bad}")).status_code == 404
    assert (await client.get("/api/v1/disciplines")).json()["total"] == 8
    assert (await client.get("/api/v1/disciplines/medical-health")).json()["methodologies"]


async def test_switched_off_skill(client, monkeypatch):
    async def off(_):
        return {"05-statistical-analysis"}

    monkeypatch.setattr(catalog, "disabled_skills", off)
    assert (await client.get("/api/v1/skills/05-statistical-analysis")).json()["available"] is False
