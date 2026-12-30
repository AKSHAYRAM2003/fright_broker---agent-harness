"""Chooses the model for each call. The rules are plain code, so a choice can always be explained.

- Normal steps: MODEL_NAME, then MODEL_FALLBACKS in order if it does not answer.
- After two refused actions in a row: MODEL_STRONG, until the turn ends.
- Photos and voice notes: MODEL_IMAGE and MODEL_VOICE. A second reading starts from the next model in the list.
- Every list may mix providers, so one provider's outage is covered by another.
- A model that just failed is rested for five minutes, unless every model has failed.
"""
import json
import time
from typing import Callable, Mapping

from .base import Media, ModelError, Reading, Reply
from .gateway import GatewayModel
from .providers import PROVIDERS, names, split

REST_SECONDS = 300
REFUSALS_BEFORE_STRONG = 2


def refused_in_a_row(messages: list[dict]) -> int:
    n = 0
    for m in reversed(messages):
        if m["role"] == "user":
            break
        if m["role"] == "tool":
            if json.loads(m["content"]).get("ok"):
                break
            n += 1
    return n


class RoutedModel:
    def __init__(self, chat: list, strong=None, image: list = (), voice: list = (), now: Callable[[], float] = time.monotonic):
        self.chat, self.strong, self.readers, self.now = list(chat), strong, {"image": list(image), "voice": list(voice)}, now
        self.resting: dict[str, float] = {}
        self.skipped: list[str] = []

    def complete(self, messages: list[dict], tools: list[dict]) -> Reply:
        hard = self.strong and refused_in_a_row(messages) >= REFUSALS_BEFORE_STRONG
        return self._first([self.strong, *self.chat] if hard else self.chat, lambda m: m.complete(messages, tools))

    def can_read(self, kind: str) -> bool:
        return bool(self.readers[kind])

    def read(self, media: Media, attempt: int = 0) -> Reading:
        models = self.readers[media.kind]
        turn = attempt % len(models)
        return self._first(models[turn:] + models[:turn], lambda m: m.read(media))

    def _first(self, models: list, ask):
        awake = [m for m in models if self.resting.get(m.name, 0) <= self.now()]
        failed, wasted = [], []
        for m in awake or models:
            try:
                answer = ask(m)
            except ModelError as e:
                self.resting[m.name] = self.now() + REST_SECONDS
                failed.append(f"{m.name}: {e}")
                wasted += e.wasted
                continue
            self.resting.pop(m.name, None)
            answer.failed, answer.wasted = failed, wasted
            return answer
        raise ModelError(" ".join(failed), wasted=wasted)


def router_from_env(env: Mapping[str, str], real_people: bool = False) -> RoutedModel:
    """Uses every provider that has a key. Models of a provider without one are skipped and listed in `skipped`.
    With `real_people`, so are those of providers that are only for tests."""
    if not any(env.get(p.key) for p in PROVIDERS.values()):
        raise ValueError(f"Set {' or '.join(p.key for p in PROVIDERS.values())} in .env (run: python -m harness.keys set <provider>).")
    skipped: dict[str, str] = {}

    def models(*settings: str) -> list[GatewayModel]:
        found = []
        for name in dict.fromkeys(n for s in settings for n in names(env, s)):
            provider, model = split(name)
            if real_people and provider.test_only:
                skipped[name] = f"{name} is skipped: {provider.name} is only for made-up loads, and real WhatsApp is set up here."
            elif env.get(provider.key):
                found.append(GatewayModel(provider, env[provider.key], model))
            else:
                skipped[name] = f"{name} is skipped: {provider.key} is not set."
        return found
    chat = models("MODEL_NAME", "MODEL_FALLBACKS")
    if not chat:
        raise ValueError(" ".join(skipped.values()) or "Set MODEL_NAME in .env (see .env.example).")
    routed = RoutedModel(chat, next(iter(models("MODEL_STRONG")), None), models("MODEL_IMAGE"), models("MODEL_VOICE"))
    routed.skipped = list(skipped.values())
    return routed
