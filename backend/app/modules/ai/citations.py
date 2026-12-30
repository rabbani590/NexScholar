# ruff: noqa: E501
"""Checks what an answer cites against what was really looked up."""

from __future__ import annotations

import asyncio
import json
import re
import unicodedata
from typing import Any

from .engine import EngineSession

DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>\]}|,;*`]+", re.I)
_NAME = r"[A-Z\u00C0-\u00DE][\w\u00C0-\u024F'’\-]+"
# (Smith, 2020), (Smith & Lee, 2020; Khan et al., 2019) and Smith et al. (2020)
_CITED = re.compile(rf"({_NAME})(?:\s+(?:et al\.?|(?:&|and)\s+{_NAME}))?,?\s+\(?((?:19|20)\d\d)[a-z]?\)?")
_NOT_NAMES = {
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "since",
    "until",
    "from",
    "in",
    "by",
    "after",
    "before",
    "during",
    "between",
    "version",
    "early",
    "late",
    "mid",
    "around",
    "spring",
    "summer",
    "autumn",
    "winter",
    "year",
    "and",
    "the",
    "apa",
    "iso",
    "prisma",
    "consort",
    "strobe",
    "openalex",
    "pubmed",
    "crossref",
}
MAX_LOOKUPS = 15


def dois(text: str) -> list[str]:
    found = []
    for m in DOI.findall(text):
        d = m.rstrip(".:")
        while d.endswith(")") and d.count(")") > d.count("("):
            d = d[:-1].rstrip(".")
        found.append(d.lower())
    return list(dict.fromkeys(found))


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def untraced_names(answer: str, sources: str) -> list[str]:
    """Author-year citations whose surname appears in no source of this conversation."""
    known, out = _fold(sources), []
    for m in _CITED.finditer(answer):
        name = m.group(1).removesuffix("'s").removesuffix("’s")
        if _fold(name) in _NOT_NAMES or _fold(name) in known:
            continue
        out.append(f"{name} {m.group(2)}")
    return list(dict.fromkeys(out))


async def check(answer: str, sources: str, engine: EngineSession) -> tuple[list[dict[str, Any]], list[str]]:
    """The DOIs in an answer with their state, and warnings for the reader.

    A DOI that a tool returned or the researcher supplied is `sourced`. Any other one is looked up in the registries:
    `verified`, `resolved` (exists), `mismatch`, `not_found`, `retracted`, or `unverified` when it could not be checked.
    """
    known = set(dois(sources))
    items = [
        {
            "doi": d,
            "status": "sourced" if d in known else "unverified",
            "url": f"https://doi.org/{d}",
            "title": None,
        }
        for d in dois(answer)
    ]
    todo = [i for i in items if i["status"] != "sourced"]
    if engine.online:

        async def look(item: dict[str, Any]) -> None:
            text, ok = await engine.call("verify_doi", {"doi": item["doi"]})
            try:
                r = json.loads(text)["result"] if ok else {}
            except (ValueError, KeyError):
                return
            item["status"] = r.get("status", "unverified")
            item["title"] = (r.get("record") or {}).get("title") or r.get("title")

        if todo:
            await engine.start()
            await asyncio.gather(*(look(i) for i in todo[:MAX_LOOKUPS]))
    warnings = []

    def pick(*states: str) -> list[str]:
        return [i["doi"] for i in items if i["status"] in states]

    if bad := pick("not_found"):
        warnings.append(f"These DOIs do not exist in the registries. Do not use them: {', '.join(bad)}.")
    if bad := pick("retracted"):
        warnings.append(f"These works are marked as retracted: {', '.join(bad)}.")
    if bad := pick("resolved", "mismatch"):
        warnings.append(
            f"These DOIs exist, but nothing in this conversation shows that they belong to the works cited. Compare the titles: {', '.join(bad)}."
        )
    if bad := pick("unverified"):
        warnings.append(f"These DOIs could not be checked: {', '.join(bad)}.")
    if names := untraced_names(answer, sources):
        warnings.append(
            f"These citations were not found in a search or file of this conversation, so check them before use: {'; '.join(names[:12])}."
        )
    return items, warnings
