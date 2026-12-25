"""Fits a load's history into what the model may read.

The database keeps everything. The model gets the newest turns in full, and before them a short record of older turns, written by
code and not by a model, so nothing can be invented. Cuts are made in large steps, so the start of the context rarely changes and
the gateway can reuse its cache.
"""
import json

READ_ONLY = {"get_load", "find_transporters", "compare_quotes"}
MAX_TEXT = 400


def tokens(message: dict) -> int:
    """A safe estimate. Hindi and Kannada letters cost about one token each, English about a quarter."""
    text = json.dumps(message, ensure_ascii=False)
    plain = sum(c.isascii() for c in text)
    return plain // 4 + (len(text) - plain) + 4


def newest_state_only(transcript: list[dict]) -> list[dict]:
    """Every update carries the load's whole state, and only the newest one is true. Older copies are left out."""
    out, seen = [], False
    for m in reversed(transcript):
        if m["role"] == "user":
            update = json.loads(m["content"])
            if seen and "state" in update:
                m = {**m, "content": json.dumps({k: v for k, v in update.items() if k != "state"}, ensure_ascii=False)}
            seen = seen or "state" in update
        out.append(m)
    return out[::-1]


def fit(transcript: list[dict], limit: int) -> list[dict]:
    transcript = newest_state_only(transcript)
    turns: list[list[dict]] = []
    for m in transcript:
        if m["role"] == "user" or not turns:
            turns.append([])
        turns[-1].append(m)
    sizes = [sum(map(tokens, t)) for t in turns]
    record_limit = limit // 4
    start = total = 0
    for i, size in enumerate(sizes):
        total += size
        if total > limit - record_limit:
            while start < i and total > limit // 3:
                total -= sizes[start]
                start += 1
    if not start:
        return transcript
    return [_record([m for t in turns[:start] for m in t], record_limit), *(m for t in turns[start:] for m in t)]


def _record(messages: list[dict], limit: int) -> dict:
    results = {m["tool_call_id"]: json.loads(m["content"]) for m in messages if m["role"] == "tool"}
    lines: list[tuple[bool, str]] = []  # (from the broker, text)
    for m in messages:
        if m["role"] == "user":
            lines += [line for e in json.loads(m["content"]).get("events", []) if (line := _event(e))]
        for c in m.get("tool_calls") or []:
            name, result = c["function"]["name"], results.get(c["id"], {})
            if result.get("ok") and name not in READ_ONLY:
                ids = {k: v for k, v in result.items() if k.endswith("_id")}
                lines.append((False, f"You: {name} {c['function']['arguments'][:MAX_TEXT]} → {json.dumps(ids) if ids else 'done'}"))
    build = lambda kept, left_out: {"role": "user", "content": json.dumps(
        {"earlier_on_this_load": kept, **({"older_lines_left_out": left_out} if left_out else {})}, ensure_ascii=False)}
    kept, left_out = list(lines), 0
    size = sum(tokens({"content": t}) for _, t in kept)
    for line in lines:
        if size <= limit * 3 // 4:
            break
        if not line[0]:
            kept.remove(line)
            size -= tokens({"content": line[1]})
            left_out += 1
    return build([t for _, t in kept], left_out)


def _event(e: dict):
    if e["kind"] == "message":
        text = e["message_text"]
        return False, f"{e['message_id']} from {e['from']}: {text[:MAX_TEXT]}{'…' if len(text) > MAX_TEXT else ''}"
    if e["kind"] == "broker_message":
        return True, f"Broker: {e['text']}"
    if e["kind"] == "broker_decision":
        return True, f"Broker {e['decision']} {e['approval_id']} ({e['tool']}). {e['note']}".strip()
    return None
