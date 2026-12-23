from dataclasses import dataclass
from typing import Protocol


class ModelError(Exception):
    """The model could not give a usable reply. The load waits; nothing is guessed."""


@dataclass
class Reply:
    message: dict  # the raw assistant message, replayed unchanged on the next call
    tokens: int


class Model(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> Reply: ...
