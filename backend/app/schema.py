"""Writes the API's schema for the website, without the texts.

python -m app.schema ../frontend/lib/openapi.json, then npm run types in frontend/."""

import json
import re
import sys
from pathlib import Path


def bare(x, named: bool = False):
    """Without descriptions and titles. ``named`` says that the keys here are names of fields or paths, and all stay."""
    if isinstance(x, list):
        return [bare(v) for v in x]
    if not isinstance(x, dict):
        return x
    return {k: bare(v, k in ("properties", "schemas", "paths") and not named) for k, v in sorted(x.items())
            if named or k not in ("description", "title", "summary", "operationId", "examples", "tags")}


def for_website() -> dict:
    from app.main import app

    doc = json.loads(json.dumps(app.openapi()))
    for ways in doc["paths"].values():
        for way in ways.values():
            way["responses"] = {s: r for s, r in way["responses"].items() if s[0] == "2"}
    doc = bare(doc)
    shapes = doc["components"]["schemas"]
    answers = [r for ways in doc["paths"].values() for way in ways.values() for r in way["responses"].values()]
    for name in shapes.keys() - named_in(answers, shapes):
        # What a screen sends: a field with a default may be left out.
        for field in shapes[name].get("properties", {}).values():
            field.pop("default", None)
    return doc


def named_in(x, shapes: dict) -> set[str]:
    """Every shape that is reached from here."""
    found, todo = set(), {json.dumps(x)}
    while todo:
        new = set(re.findall(r'"#/components/schemas/([^"]+)"', todo.pop())) - found
        found |= new
        todo |= {json.dumps(shapes[n]) for n in new}
    return found


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(for_website(), ensure_ascii=False, separators=(",", ":")) + "\n")
