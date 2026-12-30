"""A stand-in for the Claude API, for tests only.

It speaks the Messages API well enough to exercise streaming, structured output and token
accounting. Its text says that it is a test reply, so it can never pass for a real answer.
Run it with ANTHROPIC_BASE_URL pointing here. Never use it outside a test stack.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TEXT = ("[test double, not a real answer] Predictive maintenance studies need checking against "
        "retrieved sources before a gap is claimed.")
USAGE = {"input_tokens": 1200, "output_tokens": 300, "cache_creation_input_tokens": 0,
         "cache_read_input_tokens": 800}


def instance(schema, root=None):
    """The smallest value that fits a JSON schema."""
    root = root or schema
    if "$ref" in schema:
        node = root
        for part in schema["$ref"].lstrip("#/").split("/"):
            node = node[part]
        return instance(node, root)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    for key in ("anyOf", "oneOf", "allOf"):
        if key in schema:
            return instance(schema[key][0], root)
    kind = schema.get("type", "object")
    kind = kind[0] if isinstance(kind, list) else kind
    if kind == "object":
        return {k: instance(v, root) for k, v in schema.get("properties", {}).items()}
    if kind == "array":
        return [instance(schema.get("items", {"type": "string"}), root)] * max(schema.get("minItems", 1), 1)
    return {"string": "test double", "integer": schema.get("minimum", 1), "number": schema.get("minimum", 0.5),
            "boolean": True, "null": None}[kind]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _json(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._json(200, {"ok": True})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        path = self.path.split("?")[0]
        if path.endswith("/count_tokens"):
            return self._json(200, {"input_tokens": 1200})
        if not path.endswith("/messages"):
            return self._json(404, {"type": "error", "error": {"type": "not_found_error", "message": path}})
        fmt = (req.get("output_config") or {}).get("format") or req.get("output_format")
        block = {"type": "text", "text": json.dumps(instance(fmt["schema"])) if fmt else TEXT}
        stop = "end_turn"
        choice = req.get("tool_choice") or {}
        if choice.get("type") in ("tool", "any"):
            tool = next(t for t in req["tools"] if choice["type"] == "any" or t["name"] == choice["name"])
            block = {"type": "tool_use", "id": "toolu_test", "name": tool["name"],
                     "input": instance(tool["input_schema"])}
            stop = "tool_use"
        msg = {"id": "msg_test", "type": "message", "role": "assistant", "model": req["model"],
               "content": [block], "stop_reason": stop, "stop_sequence": None, "usage": USAGE}
        if not req.get("stream"):
            return self._json(200, msg)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()

        def event(name, **data):
            self.wfile.write(f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n".encode())
            self.wfile.flush()

        event("message_start", message={**msg, "content": [], "stop_reason": None,
                                        "usage": {**USAGE, "output_tokens": 1}})
        if block["type"] == "text":
            event("content_block_start", index=0, content_block={"type": "text", "text": ""})
            words = block["text"].split(" ")
            for i, word in enumerate(words):
                delta = word if i == len(words) - 1 else word + " "
                event("content_block_delta", index=0, delta={"type": "text_delta", "text": delta})
        else:
            event("content_block_start", index=0, content_block={**block, "input": {}})
            event("content_block_delta", index=0,
                  delta={"type": "input_json_delta", "partial_json": json.dumps(block["input"])})
        event("content_block_stop", index=0)
        event("message_delta", delta={"stop_reason": stop, "stop_sequence": None}, usage=USAGE)
        event("message_stop")
        self.close_connection = True


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9100), Handler).serve_forever()
