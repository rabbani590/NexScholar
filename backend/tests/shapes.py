"""Compares answers with the OpenAPI schema, so that the types of the website, which are made from it, stay true."""

import re
from datetime import date, datetime
from uuid import UUID

PATTERNS = {"uuid": UUID, "date-time": datetime.fromisoformat, "date": date.fromisoformat}


def is_open(s: dict) -> bool:
    """A schema that says nothing, or only that it is some object or some list."""
    if "$ref" in s or "enum" in s or "const" in s:
        return False
    if "anyOf" in s:
        return any(map(is_open, s["anyOf"]))
    if s.get("type") == "array":
        return is_open(s.get("items", {}))
    return "type" not in s or (s["type"] == "object" and "properties" not in s
                               and s.get("additionalProperties") in (None, True))


def answer_schema(doc: dict, method: str, path: str, status: int) -> dict | None:
    got = doc["paths"].get(path, {}).get(method.lower(), {}).get("responses", {}).get(str(status), {})
    return got.get("content", {}).get("application/json", {}).get("schema")


def differences(doc: dict, value, s: dict, at: str = "") -> list[str]:
    """What the schema does not say about this value, with the place."""
    if "$ref" in s:
        s = doc["components"]["schemas"][s["$ref"].split("/")[-1]]
    if "anyOf" in s:
        tries = [differences(doc, value, x, at) for x in s["anyOf"]]
        return min(tries, key=len)
    if "const" in s or "enum" in s:
        return [] if value in s.get("enum", [s.get("const")]) else [f"{at}: {value!r} is not one of the values"]
    kind = s.get("type")
    if kind is None:
        return []
    fits = {"null": value is None, "string": isinstance(value, str), "boolean": isinstance(value, bool),
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "number": isinstance(value, int | float) and not isinstance(value, bool),
            "array": isinstance(value, list), "object": isinstance(value, dict)}[kind]
    if not fits:
        return [f"{at}: {type(value).__name__} instead of {kind}"]
    if kind == "string" and s.get("format") in PATTERNS:
        try:
            PATTERNS[s["format"]](value)
        except ValueError:
            return [f"{at}: not a {s['format']}"]
    if kind == "array":
        return list(dict.fromkeys(d for x in value for d in differences(doc, x, s.get("items", {}), at + "[]")))
    if kind == "object":
        named, more = s.get("properties", {}), s.get("additionalProperties", not s.get("properties"))
        out = [f"{at}.{k}: missing" for k in s.get("required", []) if k not in value]
        for k, v in value.items():
            if k in named:
                out += differences(doc, v, named[k], f"{at}.{k}")
            elif not more:
                out.append(f"{at}.{k}: not in the schema")
            elif isinstance(more, dict):
                out += differences(doc, v, more, f"{at}.*")
        return list(dict.fromkeys(out))
    return []


class Checked:
    """The app, with every JSON answer of a known path compared with the schema."""

    def __init__(self, app):
        self.app, self.doc = app, app.openapi()

    async def __call__(self, scope, receive, send):
        head, body = {}, []

        async def look(message):
            if message["type"] == "http.response.start":
                head.update(message)
            elif message["type"] == "http.response.body":
                body.append(message.get("body", b""))
            await send(message)

        await self.app(scope, receive, look)
        kind = dict(head.get("headers", [])).get(b"content-type", b"")
        route = scope.get("route")
        if route is None or head["status"] >= 300 or not kind.startswith(b"application/json"):
            return
        names = [p for p in self.doc["paths"] if p.endswith(route.path) and matches(p, scope["path"])]
        schema = answer_schema(self.doc, scope["method"], names[0], head["status"]) if names else None
        if schema is not None:
            import json

            found = differences(self.doc, json.loads(b"".join(body)), schema)
            assert not found, f"{scope['method']} {names[0]} does not answer as its schema says: {found[:12]}"


def matches(template: str, path: str) -> bool:
    return re.fullmatch(re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(template)), path) is not None
