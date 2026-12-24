import json

import pytest

from harness.model.base import Media, ModelError, Reading, Reply, Usage
from harness.model.gateway import clean
from harness.model.router import RoutedModel

USER = {"role": "user", "content": "hi"}


class Fake:
    def __init__(self, name, fail=False):
        self.name, self.fail, self.calls = name, fail, 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.fail:
            raise ModelError(f"{self.name} is down")
        return Reply({"role": "assistant", "content": self.name}, 10, model=self.name)

    def read(self, media):
        self.calls += 1
        if self.fail:
            raise ModelError(f"{self.name} is down")
        return Reading(self.name, 5, model=self.name)


class Time:
    now = 0.0

    def __call__(self):
        return self.now


def failed(n):
    calls = [{"id": f"c{i}", "type": "function", "function": {"name": "record_quote", "arguments": "{}"}} for i in range(n)]
    return [USER, {"role": "assistant", "content": None, "tool_calls": calls},
            *[{"role": "tool", "tool_call_id": c["id"], "content": json.dumps({"ok": False, "error": "no"})} for c in calls]]


def test_fallback_answers_when_the_main_model_is_down():
    a, b = Fake("a", fail=True), Fake("b")
    r = RoutedModel([a, b]).complete([USER], [])
    assert r.model == "b" and r.failed == ["a: a is down"]


def test_a_model_that_just_failed_is_rested_then_tried_again():
    t, a, b = Time(), Fake("a", fail=True), Fake("b")
    m = RoutedModel([a, b], now=t)
    m.complete([USER], [])
    m.complete([USER], [])
    assert a.calls == 1
    t.now, a.fail = 400, False
    assert m.complete([USER], []).model == "a"


def test_all_models_down_is_one_error_and_rested_models_are_still_tried():
    a, b = Fake("a", fail=True), Fake("b", fail=True)
    m = RoutedModel([a, b])
    for _ in range(2):
        with pytest.raises(ModelError, match="a is down.*b is down"):
            m.complete([USER], [])
    assert a.calls == 2


def test_stronger_model_takes_over_only_after_repeated_refused_actions():
    m = RoutedModel([Fake("normal")], strong=Fake("strong"))
    assert m.complete(failed(1), []).model == "normal"
    assert m.complete(failed(2), []).model == "strong"
    assert m.complete([*failed(2), {"role": "assistant", "content": "ok"}, USER], []).model == "normal"


def test_photos_and_voice_use_their_own_models_and_second_reading_uses_another():
    m = RoutedModel([Fake("chat")], image=[Fake("eyes")], voice=[Fake("ears1"), Fake("ears2")])
    assert m.read(Media("image", "image/png", b"x")).model == "eyes"
    voice = Media("voice", "audio/ogg", b"x")
    assert [m.read(voice, attempt).model for attempt in (0, 1)] == ["ears1", "ears2"]
    assert m.can_read("voice") and not RoutedModel([Fake("chat")]).can_read("voice")


def test_private_reasoning_is_replayed_only_to_the_model_that_wrote_it():
    said = {"role": "assistant", "content": "x", "reasoning_details": [1], "_model": "a"}
    assert clean([said], "a") == [{"role": "assistant", "content": "x", "reasoning_details": [1]}]
    assert clean([said], "b") == [{"role": "assistant", "content": "x"}]


def test_an_empty_answer_is_not_sent_back():
    """A model may end its turn with private reasoning only. Without that reasoning nothing is left, and providers refuse an empty message."""
    asked = {"role": "user", "content": "hi"}
    silent = {"role": "assistant", "content": None, "reasoning_content": "done", "_model": "a"}
    acted = {"role": "assistant", "content": None, "tool_calls": [{"id": "1"}], "_model": "a"}
    assert clean([asked, silent, acted], "a", only_standard_fields=True) == [asked, {"role": "assistant", "content": None, "tool_calls": [{"id": "1"}]}]
    assert clean([asked, silent], "b") == [asked]
    assert clean([asked, silent], "a") == [asked, {"role": "assistant", "content": None, "reasoning_content": "done"}]


def test_what_a_failed_model_cost_is_passed_on():
    class CutOff(Fake):
        def complete(self, messages, tools):
            raise ModelError("cut off", wasted=[Usage(8000, model=self.name, cost=0.1)])
    r = RoutedModel([CutOff("a"), Fake("b")]).complete([USER], [])
    assert r.tokens == 10 and [u.tokens for u in r.wasted] == [8000]
    with pytest.raises(ModelError) as e:
        RoutedModel([CutOff("a"), CutOff("b")]).complete([USER], [])
    assert [u.model for u in e.value.wasted] == ["a", "b"]
