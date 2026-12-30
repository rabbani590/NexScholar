# ruff: noqa: E501
"""The skills and discipline packs of the research engine, read from its own files.

Nothing is copied: names, steps, inputs, outputs and example requests come from `skills/`, `disciplines/` and the
request texts in `evals/`, so an update of the engine shows up here. Only the grouping below is ours.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import yaml

from app.modules.ai.config import engine_root

ENTRY_SKILL = "00-start-here"  # chooses a first step for someone without a task; not one of the 34

CATEGORIES: list[tuple[str, str, tuple[int, ...]]] = [
    ("discovery", "Research discovery", (1, 2, 3, 13)),
    ("design", "Research design", (4, 16, 23, 21)),
    ("analysis", "Research analysis", (5, 15, 14, 8, 30, 27, 29, 28)),
    ("development", "Research development", (6, 7, 9, 22, 17, 26)),
    ("publication", "Publication and academic growth", (10, 24, 25, 18, 31, 32, 33, 34)),
    ("additional", "Additional capabilities", (11, 12, 19, 20)),
]

# Product names from the NexScholar specification.
TITLES = dict(
    enumerate(
        (
            "Research Topic Discovery",
            "Literature Review Intelligence",
            "Research Paper Intelligence",
            "Research Methodology Designer",
            "Statistical and Data Analysis",
            "Academic Research Writer",
            "Citation and Reference Intelligence",
            "Research Visualization",
            "Thesis Development Assistant",
            "Journal Publication Intelligence",
            "PhD Viva Preparation",
            "Research Supervisor Assistant",
            "Research Knowledge Graph",
            "Systematic Review Automation",
            "Meta-analysis and Evidence Synthesis",
            "Qualitative Research Intelligence",
            "Research Reproducibility Engine",
            "Grant and Funding Intelligence",
            "Laboratory and Experimental Research Manager",
            "Academic Presentation Intelligence",
            "Research Ethics and Compliance",
            "Research Data Management",
            "Survey and Questionnaire Designer",
            "Academic Peer Review Simulator",
            "Patent and IP Intelligence",
            "Research Software Engineering",
            "Simulation and Modelling",
            "Bibliometric Analysis",
            "GIS and Geospatial Research",
            "AI Model Evaluation",
            "Academic Career Intelligence",
            "Research Impact Assessment",
            "Conference and Collaboration Intelligence",
            "Academic Translation",
        ),
        1,
    )
)


@dataclass(frozen=True)
class Skill:
    id: str
    number: int
    name: str
    summary: str
    description: str
    category: str
    capabilities: tuple[str, ...]
    inputs: tuple[str, ...]
    main_output: str
    outputs: str
    limits: tuple[str, ...]
    example_prompts: tuple[str, ...]
    templates: tuple[dict, ...]
    instructions: str  # SKILL.md without its header


def _plain(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s+", " ", re.sub(r"\*\*|`", "", text)).strip()


def _sections(body: str) -> dict[str, str]:
    parts = re.split(r"^## +(.+?)\s*$", body, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def _items(text: str, mark: str) -> tuple[str, ...]:
    return tuple(_plain(m) for m in re.findall(rf"^{mark}\s+(.+)$", text, flags=re.M))


def _load(folder) -> Skill:
    raw = (folder / "SKILL.md").read_text(encoding="utf-8")
    _, head, body = raw.split("---", 2)
    meta = yaml.safe_load(head)
    title = re.search(r"^# +(.+)$", body, re.M)
    sec = _sections(body)
    summary = _plain(body[title.end() :].split("\n## ", 1)[0]) if title else ""
    steps = [
        _plain(re.sub(r"^\w+\.\s*", "", h)) for h in re.findall(r"^### +(.+)$", sec.get("Workflow", ""), re.M)
    ]
    out = sec.get("Outputs", "")
    main = re.search(r"\*\*Main result:\*\*\s*(.+)", out)
    first = main.group(1) if main else ""
    rest = out.replace(main.group(0), "") if main else out
    prompts = []
    prompt = engine_root() / "evals" / f"activate-{folder.name}" / "prompt.md"
    if prompt.is_file():
        prompts.append(_plain(prompt.read_text(encoding="utf-8").split("---", 2)[-1]))
    for ex in sorted((folder / "examples").glob("*.md")):
        prompts += [
            _plain(q).strip('"')
            for q in re.findall(r'\*\*Request[^*]*\*\*\s*("[^"\n]+")', ex.read_text(encoding="utf-8"))
        ]
    number = int(folder.name[:2])
    return Skill(
        id=folder.name,
        number=number,
        name=TITLES.get(number) or (_plain(title.group(1)) if title else folder.name),
        summary=summary,
        description=meta["description"],
        category=next((c for c, _, ns in CATEGORIES if number in ns), "start"),
        capabilities=tuple(re.sub(r"\s*\(researcher gate\)", " (you decide)", s) for s in steps),
        inputs=_items(sec.get("First questions", ""), r"\d+\."),
        main_output=_plain(re.sub(r"Give this first\..*", "", first)),
        outputs=_plain(rest),
        limits=_items(sec.get("Boundaries", ""), "-"),
        example_prompts=tuple(dict.fromkeys(p for p in prompts if p)),
        templates=tuple(
            {
                "id": f.name,
                "name": f.stem.replace("-", " ").capitalize(),
                "path": f"skills/{folder.name}/templates/{f.name}",
            }
            for f in sorted((folder / "templates").glob("*"))
            if f.is_file()
        ),
        instructions=body.strip(),
    )


@lru_cache
def all_skills() -> dict[str, Skill]:
    """The 34 skills in the engine's order, and the entry skill under its own id."""
    return {
        f.name: _load(f) for f in sorted((engine_root() / "skills").iterdir()) if (f / "SKILL.md").is_file()
    }


def skills() -> list[Skill]:
    return [s for s in all_skills().values() if s.id != ENTRY_SKILL]


@lru_cache
def disciplines() -> dict[str, dict]:
    out = {}
    for f in sorted((engine_root() / "disciplines").glob("*/pack.yaml")):
        out[f.parent.name] = yaml.safe_load(f.read_text(encoding="utf-8"))
    return out


def discipline_text(discipline: str, skill_numbers: list[int]) -> str:
    """The guide of a field, its methods and conventions, and its settings for the chosen skills."""
    pack = disciplines()[discipline]
    guide = (engine_root() / "disciplines" / discipline / "guide.md").read_text(encoding="utf-8")
    settings = {
        k: v
        for k, v in (pack.get("skill_settings") or {}).items()
        if k[:2].isdigit() and int(k[:2]) in skill_numbers
    }
    brief = {k: v for k, v in pack.items() if k not in ("terminology", "skill_settings", "subfields")}
    if settings:
        brief["skill_settings"] = settings
    return f"{guide.strip()}\n\nPack ({discipline}):\n{yaml.safe_dump(brief, sort_keys=False, allow_unicode=True, width=1000)}"


async def disabled_skills(session) -> set[str]:
    """Skills an administrator has switched off."""
    from app.modules.registry import load

    admin = load("admin", "service")
    return set(await admin.disabled_skills(session)) if admin and hasattr(admin, "disabled_skills") else set()
