import json

from harness.runtime.context import fit, tokens


def turn(n, text="46k final", size=0):
    call = {"id": f"c{n}", "type": "function", "function": {"name": "record_quote", "arguments": json.dumps({"message_id": f"M{n}", "amount": 46000})}}
    return [{"role": "user", "content": json.dumps({"events": [{"kind": "message", "message_id": f"M{n}", "from": "TR_01", "sender_type": "transporter", "message_text": text}], "filler": "s" * size})},
            {"role": "assistant", "content": None, "tool_calls": [call]},
            {"role": "tool", "tool_call_id": f"c{n}", "content": json.dumps({"ok": True, "quote_id": f"Q{n}"})},
            {"role": "assistant", "content": "done"}]


def history(n, size=2000):
    return [m for i in range(n) for m in turn(i, text=f"price number {i}", size=size)]


def test_short_history_is_untouched():
    h = history(2)
    assert fit(h, 10_000) == h


def test_only_the_newest_state_is_sent():
    update = lambda n: {"role": "user", "content": json.dumps({"time": n, "events": [{"kind": "timer", "reason": f"r{n}"}], "state": {"quotes": n}})}
    h = [update(1), {"role": "assistant", "content": "ok"}, update(2)]
    first, _, last = fit(h, 10_000)
    assert "state" not in json.loads(first["content"]) and json.loads(first["content"])["events"][0]["reason"] == "r1"
    assert last == h[2] and "state" in json.loads(h[0]["content"])  # the saved history itself is not touched


def test_long_history_fits_and_keeps_the_newest_turn_whole():
    h = history(40)
    out = fit(h, 5_000)
    assert sum(map(tokens, out)) <= 5_000 and out[-4:] == h[-4:]


def test_what_people_said_and_what_was_done_survives_the_cut():
    digest = fit(history(12), 5_000)[0]["content"]
    assert "M0 from TR_01: price number 0" in digest and "record_quote" in digest and "Q0" in digest


def test_broker_instructions_are_never_dropped():
    h = [{"role": "user", "content": json.dumps({"events": [{"kind": "broker_message", "text": "Never use open trucks"}], "state": "x" * 2000})},
         {"role": "assistant", "content": "ok"}, *history(400)]
    out = fit(h, 5_000)
    assert "Never use open trucks" in out[0]["content"] and sum(map(tokens, out)) <= 5_000


def test_tool_calls_and_results_are_never_separated():
    h = history(30)
    for cut in range(1, len(h)):
        calls, open_ = fit(h[:cut], 3_000), set()
        for m in calls:
            open_ |= {c["id"] for c in m.get("tool_calls", [])}
            assert m["role"] != "tool" or m["tool_call_id"] in open_


def test_start_of_the_context_changes_rarely_so_the_gateway_cache_works():
    starts = [json.dumps(fit(history(n), 6_000)[0]) for n in range(1, 41)]
    assert len(set(starts)) <= 14


def test_indian_scripts_are_counted_as_heavier():
    assert tokens({"content": "ಬೆಂಗಳೂರು" * 10}) > tokens({"content": "bengaluru" * 10})
