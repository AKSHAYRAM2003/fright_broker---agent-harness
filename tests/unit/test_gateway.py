import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from harness.model.base import ModelError
from harness.model.gateway import GatewayModel, settings_from_env

OK = {"id": "1", "object": "chat.completion", "created": 1, "model": "m", "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
      "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": None, "reasoning_details": [{"type": "x"}],
                   "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "get_load", "arguments": "{}"}}]}}]}


@pytest.fixture
def server():
    state = {"reply": OK, "status": 200}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            state["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            out = json.dumps(state["reply"]).encode()
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{s.server_port}/v1"
    yield state
    s.shutdown()


def model(server, **kw):
    return GatewayModel(server["url"], "k", "vendor/model", max_retries=0, **kw)


def test_reply_keeps_reasoning_for_replay(server):
    r = model(server).complete([{"role": "user", "content": "hi"}], [])
    assert r.tokens == 7 and r.message["reasoning_details"] and r.message["tool_calls"][0]["id"] == "c1"


def test_openrouter_requests_private_tool_capable_providers(server):
    model(server, openrouter=True).complete([{"role": "user", "content": "hi"}], [])
    assert server["body"]["provider"] == {"require_parameters": True, "data_collection": "deny"}


def test_other_gateways_get_no_openrouter_fields(server):
    model(server).complete([{"role": "user", "content": "hi"}], [])
    assert "provider" not in server["body"]


@pytest.mark.parametrize("change", [{"status": 503}, {"status": 401}, {"reply": {"error": {"message": "no provider"}}}])
def test_failures_become_model_errors(server, change):
    server.update(change)
    with pytest.raises(ModelError):
        model(server).complete([{"role": "user", "content": "hi"}], [])


def test_cut_off_reply_is_not_used(server):
    server["reply"] = json.loads(json.dumps(OK))
    server["reply"]["choices"][0]["finish_reason"] = "length"
    with pytest.raises(ModelError):
        model(server).complete([{"role": "user", "content": "hi"}], [])


def test_settings(monkeypatch):
    env = {"MODEL_BASE_URL": "https://openrouter.ai/api/v1", "MODEL_API_KEY": "k", "MODEL_NAME": "a/b"}
    assert settings_from_env(env)["openrouter"] is True
    assert settings_from_env({**env, "MODEL_BASE_URL": "https://api.experientiallabs.ai/v1"})["openrouter"] is False
    with pytest.raises(ValueError, match="MODEL_API_KEY"):
        settings_from_env({**env, "MODEL_API_KEY": ""})
    with pytest.raises(ValueError, match="https"):
        settings_from_env({**env, "MODEL_BASE_URL": "http://example.com/v1"})
