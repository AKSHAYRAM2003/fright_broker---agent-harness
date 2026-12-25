"""A fake model that follows a script. For tests and the offline demo only."""
import json
from typing import Callable, Union

from .base import ModelError, Reading, Reply


def call(tool: str, **args) -> dict:
    return {"tool": tool, "args": args}


def say(text: str) -> str:
    return text


Step = Union[str, dict, list, Callable]


class ScriptedModel:
    def __init__(self, steps):
        self.steps, self.calls, self.seen, self.offered, self.readings = list(steps), 0, [], [], []

    def can_read(self, kind) -> bool:
        return bool(self.readings)

    def read(self, media, attempt=0) -> Reading:
        """Set `readings` to a list of texts, or ModelErrors to raise."""
        text = self.readings.pop(0)
        if isinstance(text, ModelError):
            raise text
        return Reading(text, 100, model="scripted")

    def complete(self, messages, tools) -> Reply:
        self.calls += 1
        self.seen.append(json.loads(json.dumps(messages)))
        self.offered.append(tools)
        step: Step = self.steps.pop(0) if self.steps else "Nothing more to do."
        if callable(step):
            step = step(messages)
        if isinstance(step, str):
            return Reply({"role": "assistant", "content": step}, 100, model="scripted")
        calls = step if isinstance(step, list) else [step]
        return Reply({"role": "assistant", "content": None, "tool_calls": [
            {"id": f"call_{len(messages)}_{i}", "type": "function", "function": {"name": c["tool"], "arguments": json.dumps(c["args"])}}
            for i, c in enumerate(calls)]}, 100, model="scripted")
