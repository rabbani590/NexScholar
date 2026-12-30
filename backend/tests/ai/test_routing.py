import pytest

from app.modules.ai.citations import dois, untraced_names
from app.modules.ai.errors import NotConfigured
from app.modules.ai.routing import Route, by_keywords, route
from app.modules.skills import catalog

from .fake_claude import reply, routed, text


async def test_router_chooses_several_skills(claude, make_client):
    claude.script = [
        routed(
            "01-topic-discovery",
            "02-literature-review",
            "03-paper-analysis",
            disciplines=["computer-science-ai", "engineering-technology"],
            literature=True,
        )
    ]
    r = await route(
        "Help me identify research gaps in AI-based predictive maintenance.",
        user_id=(await make_client()).user.id,
    )
    assert (
        r.skills == ["01-topic-discovery", "02-literature-review", "03-paper-analysis"]
        and len(r.disciplines) == 2
        and r.tier == "research"
    )
    sent = claude.requests[0]
    assert sent["model"] == "claude-haiku-5-5" and all(
        s.id in sent["system"][0]["text"] for s in catalog.skills()
    )


async def test_switched_off_skills_are_not_offered(claude, make_client):
    claude.script = [routed("05-statistical-analysis")]
    r = await route(
        "Which test?", user_id=(await make_client()).user.id, disabled={"05-statistical-analysis"}
    )
    assert (
        r.skills == []
        and "05-statistical-analysis"
        not in claude.requests[0]["output_config"]["format"]["schema"]["properties"]["skills"]["items"][
            "enum"
        ]
    )


async def test_chosen_skill_wins(claude, make_client):
    claude.script = [routed("02-literature-review", complexity="simple")]
    r = await route(
        "x",
        user_id=(await make_client()).user.id,
        chosen=["34-academic-translation"],
        discipline="arts-humanities",
    )
    assert (r.skills, r.disciplines, r.mode, r.tier) == (
        ["34-academic-translation"],
        ["arts-humanities"],
        "manual",
        "standard",
    )


async def test_keywords_when_the_router_fails(claude, make_client):
    user = (await make_client()).user
    claude.script = [500, reply(text("not json"))]
    r = await route("Translate my abstract into Hindi", user_id=user.id)
    assert r.skills == ["34-academic-translation"] and r.mode == "keywords"
    assert (
        await route("and now?", user_id=user.id, previous=Route(skills=["05-statistical-analysis"]))
    ).skills == ["05-statistical-analysis"]


async def test_missing_key_is_not_hidden_by_keywords(claude, make_client):
    claude.script = [401]
    with pytest.raises(NotConfigured):
        await route("Translate", user_id=(await make_client()).user.id)


@pytest.mark.parametrize("skill", [s.id for s in catalog.skills()])
def test_keywords_never_leave_the_library(skill):
    ids = {s.id for s in catalog.skills()}
    for p in catalog.all_skills()[skill].example_prompts:
        assert set(by_keywords(p, catalog.skills()).skills) <= ids


def test_reading_citations():
    assert dois("See https://doi.org/10.1000/xyz(1)2. and (10.1000/ABC), 10.1000/abc") == [
        "10.1000/xyz(1)2",
        "10.1000/abc",
    ]
    src = "Müller found this. Garcia, J."
    assert untraced_names(
        "As Muller et al. (2019) and (Garcia & Lee, 2020; Invented, 2021) say, since May 2020 and In 2021",
        src,
    ) == ["Invented 2021"]
