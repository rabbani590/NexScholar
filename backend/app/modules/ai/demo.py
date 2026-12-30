# ruff: noqa: E501
"""Stand-in answers for clicking through the assistant before a Claude API key exists.

Nothing is sent to Claude, no engine tool runs and nothing is charged. The text is fixed, says what it is, and holds
no research content. AI_DEMO_MODE turns it on; production refuses to start with it, and a saved key ends it at once.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from app.modules.skills import catalog

from .routing import Route, by_keywords

if TYPE_CHECKING:
    from .orchestrator import Event, Turn

MODEL = "demo"  # stored as the model of the message, which is how a demo answer is recognised later
NOTICE = "This is a demo reply. It is not AI output and not research advice."
PAUSE = 0.03


def _text(turn: Turn, r: Route) -> str:
    skills = [catalog.all_skills()[s].name for s in r.skills]
    files = [a.name for a in turn.attachments if a.new]
    lines = [
        f"**{NOTICE}**",
        "",
        "No Claude API key has been saved yet, so your message was not sent anywhere and nobody has answered it. It was stored in this conversation, so you can see how the page works.",
        "",
        "## What happens once a key is saved",
        "",
        f"- **Skills:** {'your message matches ' + ', '.join(skills) if skills else 'the assistant picks the skills that fit your message'}.",
        "- **Tools:** searches, reference checks and calculations run while you watch. None ran for this reply.",
        "- **Answer:** it appears here word by word, with its references checked and any files ready to download.",
    ]
    if files:
        lines.append(f"- **Attached files:** {len(files)} attached. They were not read for this reply.")
    lines += ["", "An administrator can save the key in the admin area. Real answers start with the next message."]
    return "\n".join(lines)


async def run(turn: Turn) -> AsyncIterator[Event]:
    """The events of a real turn, in the same order, without tools."""
    from .orchestrator import Event, Result, route_event

    everything = [s for s in catalog.skills() if s.id not in turn.disabled]
    r = Route(skills=turn.skill_ids, mode="manual") if turn.skill_ids else by_keywords(turn.text, everything)
    r.disciplines = [turn.discipline] if turn.discipline else []
    r.reason = "Demo: chosen without AI."
    yield route_event(r)
    text = _text(turn, r)
    for piece in re.findall(r"\s*\S+", text):
        await asyncio.sleep(PAUSE)
        yield Event("delta", {"text": piece})
    yield Event("result", Result(text=text, route=r, model=MODEL, warnings=[NOTICE]))
