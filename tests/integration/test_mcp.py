import json
import sys

import pytest

from harness.model.scripted import call, say
from harness.policy import permissions
from harness.policy.permissions import Permission
from harness.tools import mcp
from tests.conftest import FULL, SHIPPER

COMMAND = {"command": sys.executable, "args": ["tests/fixtures/mcp_server.py"], "timeout": 8}
ALL = ["toll", "huge", "broken", "environment"]


@pytest.fixture(scope="module")
def prints():
    return {t["name"]: t["fingerprint"] for t in mcp.inspect("test", COMMAND)}


@pytest.fixture
def allow(monkeypatch):
    def _allow(*names, as_=Permission.AUTO):
        for n in names:
            monkeypatch.setitem(permissions.PERMISSIONS, f"test__{n}", as_)
    return _allow


def config(prints, *names, **kw):
    return {"test": {**COMMAND, "tools": {n: prints[n] for n in names}, **kw}}


def run(make, tools, name, **args):
    h = make(call(name, **args), say("ok"), more_tools=tools)
    h.receive(SHIPPER, FULL)
    h.run()
    return h, json.loads(next(m for m in h.store.transcript("L1") if m["role"] == "tool")["content"])


def test_allowed_tool_works_and_its_answer_is_marked_and_redacted(make, prints, allow):
    allow("toll")
    tools, problems = mcp.load(config(prints, "toll"))
    h, r = run(make, tools, "test__toll", origin="Bengaluru", destination="Mumbai")
    assert not problems and r["ok"] and r["from"] == "test" and '4200' in r["answer"] and "98450" not in r["answer"]


def test_tool_is_denied_until_listed_in_permissions(make, prints):
    tools, _ = mcp.load(config(prints, "toll"))
    h, r = run(make, tools, "test__toll", origin="a", destination="b")
    assert not r["ok"] and "test__toll" not in json.dumps(h.registry.schemas())


def test_only_tools_named_in_the_settings_are_loaded(prints, allow):
    allow("huge")
    assert [t.name for t in mcp.load(config(prints, "toll"))[0]] == ["test__toll"]


def test_a_tool_that_changed_since_it_was_approved_is_not_loaded(prints):
    tools, problems = mcp.load(config({**prints, "toll": "old"}, "toll"))
    assert not tools and "changed" in problems[0]


def test_outside_tools_cannot_be_given_money_powers(prints, allow):
    allow("toll", as_=Permission.ASK)
    tools, problems = mcp.load(config(prints, "toll"))
    assert not tools and "read-only" in problems[0]


@pytest.mark.parametrize("args", [{"origin": "Bengaluru", "destination": "customer pays 52000"}, {"origin": "9845012345", "destination": "x"},
                                  {"origin": "Sharma Road Carriers", "destination": "x"}])
def test_private_details_are_not_sent_out(make, prints, allow, args):
    allow("toll")
    h = make(call("record_load_details", message_id="M1", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL", shipper_rate=52000),
             call("send_rate_request", transporter_ids=["TR_01"]), call("test__toll", **args), say("ok"), more_tools=mcp.load(config(prints, "toll"))[0])
    h.receive(SHIPPER, FULL)
    h.run()
    assert not [e for e in h.store.events("L1") if e["kind"] == "tool_called"][-1]["data"]["ok"]


def test_long_answers_are_cut(make, prints, allow):
    allow("huge")
    assert len(run(make, mcp.load(config(prints, "huge"))[0], "test__huge")[1]["answer"]) < 5_000


def test_failures_reach_the_agent_as_plain_errors(make, prints, allow):
    allow("broken")
    r = run(make, mcp.load(config(prints, "broken"))[0], "test__broken")[1]
    assert not r["ok"] and "without it" in r["error"]


def test_slow_server_does_not_block_the_load(make, prints, allow):
    allow("slow")
    r = run(make, mcp.load(config(prints, "slow", timeout=2))[0], "test__slow")[1]
    assert not r["ok"] and "without it" in r["error"]


def test_server_does_not_receive_our_keys(make, prints, allow, monkeypatch):
    allow("environment")
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret")
    assert "OPENROUTER_API_KEY" not in run(make, mcp.load(config(prints, "environment"))[0], "test__environment")[1]["answer"]


def test_wrong_arguments_are_refused_before_calling(make, prints, allow):
    allow("toll")
    r = run(make, mcp.load(config(prints, "toll"))[0], "test__toll", origin="x")[1]
    assert not r["ok"] and "destination" in r["error"]


def test_dead_server_is_a_problem_not_a_crash():
    tools, problems = mcp.load({"gone": {"command": "no-such-program", "tools": {"x": "y"}}})
    assert not tools and "gone" in problems[0]


def test_broker_is_told_when_an_outside_tool_is_missing(make):
    h = make(say("ok"), tool_problems=["gone: could not connect"])
    assert any("gone" in a["reason"] for a in h.alerts())


def test_bundled_truck_guide(make):
    tools, problems = mcp.from_file()
    h, r = run(make, tools, "trucks__suggest_trucks", weight_tonnes=14)
    assert not problems and r["ok"] and "CONTAINER_32_MXL" in r["answer"] and "LCV_SMALL" not in r["answer"]
