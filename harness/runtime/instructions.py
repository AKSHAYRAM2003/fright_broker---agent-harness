"""The agent's instructions for one stage. A line in [brackets] in agent.md says when the lines below it apply."""
from pathlib import Path

from ..domain.stages import OPEN

TEXT = (Path(__file__).parent.parent / "prompts" / "agent.md").read_text(encoding="utf-8")
WHEN = {"[always]", "[before booking]", "[after booking]"}


def _only(part: str) -> str:
    kept, now = [], "[always]"
    for line in TEXT.splitlines():
        if line in WHEN:
            now = line
        elif now in ("[always]", part):
            kept.append(line)
    return "\n".join(kept)


BEFORE, AFTER_BOOKING = _only("[before booking]"), _only("[after booking]")


def instructions(status: str) -> str:
    return BEFORE if status in OPEN else AFTER_BOOKING
