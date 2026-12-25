from dataclasses import dataclass, field
from typing import Optional, Protocol


class ModelError(Exception):
    """The model could not give a usable reply. The load waits; nothing is guessed. `wasted` is what unusable answers cost."""

    def __init__(self, *args, wasted: "list[Usage] | tuple" = ()):
        super().__init__(*args)
        self.wasted = list(wasted)


@dataclass
class Usage:
    tokens: int
    model: str = ""
    cost: Optional[float] = None  # US dollars, when the gateway reports it
    cached: int = 0
    seconds: float = 0
    written: int = 0  # the part of `tokens` the model wrote, including its private reasoning
    reasoning: int = 0  # the part of `written` nobody sees
    failed: list[str] = field(default_factory=list, kw_only=True)  # models tried first that did not answer
    wasted: "list[Usage]" = field(default_factory=list, kw_only=True)  # answers that were paid for but could not be used


@dataclass
class Reply(Usage):
    message: dict = field(default_factory=dict)  # the raw assistant message, replayed on the next call

    def __init__(self, message: dict, tokens: int, **usage):
        super().__init__(tokens, **usage)
        self.message = message


@dataclass
class Reading(Usage):
    text: str = ""

    def __init__(self, text: str, tokens: int, **usage):
        super().__init__(tokens, **usage)
        self.text = text


@dataclass(frozen=True)
class Media:
    kind: str  # image or voice
    mime: str
    content: bytes
    remote_id: Optional[str] = None  # where the channel keeps it, when it still has to be fetched


class Model(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> Reply: ...

    def can_read(self, kind: str) -> bool: ...

    def read(self, media: Media, attempt: int = 0) -> Reading:
        """Writes down what a photo or voice note says. `attempt` 1 is a second, independent reading."""
