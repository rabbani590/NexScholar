# ruff: noqa: E501
"""A stand-in for the Claude API at the HTTP level: the real SDK builds the requests and reads the event stream."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import anthropic
import httpx2

USAGE = {
    "input_tokens": 1000,
    "output_tokens": 200,
    "cache_read_input_tokens": 0,
    "cache_creation_input_tokens": 0,
}


def text(value: str) -> dict:
    return {"type": "text", "text": value}


def tool(name: str, args: dict, id: str = "toolu_1") -> dict:
    return {"type": "tool_use", "id": id, "name": name, "input": args}


def reply(
    *content: dict, stop: str | None = None, usage: dict | None = None, model: str | None = None, **extra: Any
) -> dict:
    stop = stop or ("tool_use" if any(c["type"] == "tool_use" for c in content) else "end_turn")
    return {
        "content": list(content),
        "stop_reason": stop,
        "usage": {**USAGE, **(usage or {})},
        "model": model,
        **extra,
    }


def routed(*skills: str, disciplines=(), complexity="research", literature=False) -> dict:
    return reply(
        text(
            json.dumps(
                {
                    "skills": list(skills),
                    "disciplines": list(disciplines),
                    "complexity": complexity,
                    "literature": literature,
                    "reason": "It fits.",
                }
            )
        ),
        usage={"output_tokens": 50},
    )


class FakeClaude:
    def __init__(self):
        self.script: list[dict | int] = []  # replies in order; a number is an HTTP error
        self.requests: list[dict] = []
        self.pause: asyncio.Event | None = None  # when set, every answer stops halfway until it is released
        self.client = anthropic.AsyncAnthropic(
            api_key="test-key",
            max_retries=0,
            http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(self._handle)),
        )

    async def _handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append({**body, "_headers": dict(request.headers), "_path": request.url.path})
        assert self.script, "Claude was called more often than the test expects"
        r = self.script.pop(0)
        if isinstance(r, int):
            return httpx2.Response(
                r, json={"type": "error", "error": {"type": "api_error", "message": "provider secret detail"}}
            )
        return httpx2.Response(
            200,
            headers={"content-type": "text/event-stream", "request-id": "req_test"},
            stream=_Stream(self._events(body, r)),
        )

    async def _events(self, body: dict, r: dict):
        def ev(kind: str, **data):
            return f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n".encode()

        u = r["usage"]
        yield ev(
            "message_start",
            message={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": r["model"] or body["model"],
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {**u, "output_tokens": 1},
            },
        )
        for i, block in enumerate(r["content"]):
            if block["type"] == "text":
                yield ev("content_block_start", index=i, content_block={"type": "text", "text": ""})
                half = len(block["text"]) // 2
                yield ev(
                    "content_block_delta", index=i, delta={"type": "text_delta", "text": block["text"][:half]}
                )
                if self.pause and "format" not in body["output_config"]:
                    await self.pause.wait()
                yield ev(
                    "content_block_delta", index=i, delta={"type": "text_delta", "text": block["text"][half:]}
                )
            elif block["type"] == "tool_use":
                yield ev("content_block_start", index=i, content_block={**block, "input": {}})
                yield ev(
                    "content_block_delta",
                    index=i,
                    delta={"type": "input_json_delta", "partial_json": json.dumps(block["input"])},
                )
            else:
                yield ev("content_block_start", index=i, content_block=block)
            yield ev("content_block_stop", index=i)
        final = {
            "output_tokens": u["output_tokens"],
            **({"iterations": u["iterations"]} if "iterations" in u else {}),
        }
        yield ev(
            "message_delta",
            delta={
                "stop_reason": r["stop_reason"],
                "stop_sequence": None,
                **({"stop_details": r["stop_details"]} if "stop_details" in r else {}),
            },
            usage=final,
        )
        yield ev("message_stop")


class _Stream(httpx2.AsyncByteStream):
    def __init__(self, events):
        self.events = events

    async def __aiter__(self):
        async for e in self.events:
            yield e
