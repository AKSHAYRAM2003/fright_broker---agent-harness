import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from harness.model.base import Media, ModelError
from harness.model.gateway import GatewayModel
from harness.model.providers import PROVIDERS, Provider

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


def model(server, like="openrouter"):
    p = PROVIDERS[like]
    return GatewayModel(Provider(p.name, server["url"], p.key, extra=p.extra, only_standard_fields=p.only_standard_fields), "k", "vendor/model", max_retries=0)


def test_reply_keeps_reasoning_for_replay(server):
    r = model(server).complete([{"role": "user", "content": "hi"}], [])
    assert r.tokens == 7 and r.message["reasoning_details"] and r.message["tool_calls"][0]["id"] == "c1"


def test_openrouter_requests_private_tool_capable_providers(server):
    model(server).complete([{"role": "user", "content": "hi"}], [])
    assert server["body"]["provider"] == {"require_parameters": True, "data_collection": "deny"}


def test_experiential_gets_only_fields_it_accepts(server):
    m = model(server, "experiential")
    said = m.complete([{"role": "user", "content": "hi"}], []).message
    m.complete([{"role": "user", "content": "hi"}, said, {"role": "tool", "tool_call_id": "c1", "content": "{}"}], [])
    assert "provider" not in server["body"] and server["body"]["model"] == "vendor/model"
    assert set(server["body"]["messages"][1]) == {"role", "content", "tool_calls"}


@pytest.mark.parametrize("status,words", [(401, "key"), (402, "credits"), (403, "not allowed"), (429, "busy")])
def test_account_problems_are_explained(server, status, words):
    server["status"] = status
    with pytest.raises(ModelError, match=words):
        model(server).complete([{"role": "user", "content": "hi"}], [])


@pytest.mark.parametrize("change", [{"status": 503}, {"status": 401}, {"reply": {"error": {"message": "no provider"}}}])
def test_failures_become_model_errors(server, change):
    server.update(change)
    with pytest.raises(ModelError):
        model(server).complete([{"role": "user", "content": "hi"}], [])


def test_cut_off_reply_is_not_used(server):
    server["reply"] = json.loads(json.dumps(OK))
    server["reply"]["choices"][0]["finish_reason"] = "length"
    with pytest.raises(ModelError) as e:
        model(server).complete([{"role": "user", "content": "hi"}], [])
    assert [u.tokens for u in e.value.wasted] == [7]  # it was still paid for


def test_cost_and_cached_tokens_are_kept(server):
    server["reply"] = json.loads(json.dumps(OK))
    server["reply"]["usage"] |= {"cost": 0.0012, "prompt_tokens_details": {"cached_tokens": 3}, "completion_tokens_details": {"reasoning_tokens": 1}}
    r = model(server).complete([{"role": "user", "content": "hi"}], [])
    assert (r.cost, r.cached, r.written, r.reasoning, r.model) == (0.0012, 3, 2, 1, "openrouter:vendor/model") and r.message["_model"] == "openrouter:vendor/model"
    assert model(server).complete([r.message], []) and "_model" not in server["body"]["messages"][0]


@pytest.mark.parametrize("media,part", [
    (Media("image", "image/png", b"abc"), {"type": "image_url", "image_url": {"url": "data:image/png;base64,YWJj"}}),
    (Media("voice", "audio/ogg; codecs=opus", b"abc"), {"type": "input_audio", "input_audio": {"data": "YWJj", "format": "ogg"}})])
def test_media_is_sent_in_the_gateway_format(server, media, part):
    server["reply"] = json.loads(json.dumps(OK))
    server["reply"]["choices"][0] = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "46000"}}
    assert model(server).read(media).text == "46000"
    assert part in server["body"]["messages"][1]["content"] and "tools" not in server["body"]


def test_empty_reading_is_an_error(server):
    server["reply"] = json.loads(json.dumps(OK))
    server["reply"]["choices"][0] = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": ""}}
    with pytest.raises(ModelError) as e:
        model(server).read(Media("image", "image/png", b"abc"))
    assert [u.tokens for u in e.value.wasted] == [7]
