"""Checks what ClaudeClient sends and reads, against a local stand-in for the API."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from toolstorm.runner.models import ClaudeClient, Request, Usage

RESPONSE = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-5-6",
    "content": [
        {"type": "thinking", "thinking": "", "signature": "abc"},
        {"type": "tool_use", "id": "toolu_1", "name": "t", "input": {"x": 1}},
    ],
    "stop_reason": "tool_use",
    "stop_sequence": None,
    "usage": {
        "input_tokens": 5,
        "output_tokens": 7,
        "cache_read_input_tokens": 100,
        "cache_creation_input_tokens": 20,
    },
}


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch):
    bodies: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            bodies.append({**body, "beta": self.headers.get("anthropic-beta")})
            payload = json.dumps(RESPONSE).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    yield bodies
    server.shutdown()
    server.server_close()


def test_request_and_reply_shape(sent: list[dict]) -> None:
    tool = {"name": "t", "description": "d", "input_schema": {"type": "object"}}
    messages = [{"role": "user", "content": "hi"}]
    reply = ClaudeClient("claude-opus-5-6", "low").complete(Request("sys", [tool], messages))

    [body] = sent
    assert body["model"] == "claude-opus-5-6"
    assert body["output_config"] == {"effort": "low"}
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["cache_control"] == {"type": "ephemeral"}
    assert body["tools"] == [tool] and body["messages"] == messages
    assert body["beta"] is None

    assert reply.content == RESPONSE["content"]  # thinking blocks go back unchanged
    assert reply.usage == Usage(input=5, output=7, cache_read=100, cache_write=20)
    assert reply.usage.prompt == 125
    assert [(c.id, c.args) for c in reply.tool_calls] == [("toolu_1", {"x": 1})]


def test_added_tools_need_the_beta_header(sent: list[dict]) -> None:
    messages = [{"role": "user", "content": "hi"}, {"role": "system", "content": []}]
    ClaudeClient("claude-opus-5-6").complete(Request("sys", [], messages))
    assert sent[0]["beta"] == "inline-tools-2026-09-15"
    assert sent[0]["messages"] == messages


def test_unpriced_model_is_refused() -> None:
    with pytest.raises(ValueError, match="no price"):
        ClaudeClient("claude-unknown")
