"""The schema describes every answer, and the website's copy is up to date. app/schema.py says how to update it."""

import json
from pathlib import Path

from shapes import answer_schema, differences, is_open

from app.main import app
from app.schema import for_website

COPY = Path(__file__).parents[2] / "frontend/lib/openapi.json"
# Tables and statistics that the engine puts together for one screen, which shows whatever is in them.
OPEN = {("get", "/api/v1/literature/overview"), ("post", "/api/v1/literature/gaps")}


def test_every_answer_is_described():
    doc = app.openapi()
    found = {(m, p) for p, ways in doc["paths"].items() for m, way in ways.items()
             for s in way["responses"] if s[0] == "2"
             if (x := answer_schema(doc, m, p, int(s))) is not None and is_open(x)}
    assert found == OPEN


def test_the_website_has_this_schema():
    assert json.loads(COPY.read_text()) == for_website()


def test_differences_are_found():
    row = {"type": "object", "required": ["id"],
           "properties": {"id": {"type": "integer"}, "at": {"type": "string", "format": "date"}}}
    doc = {"components": {"schemas": {"Row": row}}}
    s = {"type": "array", "items": {"$ref": "#/components/schemas/Row"}}
    assert differences(doc, [{"id": 1, "at": "2026-12-31"}], s) == []
    assert differences(doc, [{"id": "1", "at": "soon", "new": 2}, {}], s) == [
        "[].id: str instead of integer", "[].at: not a date", "[].new: not in the schema", "[].id: missing"]
