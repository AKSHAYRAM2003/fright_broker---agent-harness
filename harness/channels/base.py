from typing import Protocol


class ChannelError(Exception):
    """The message was definitely not delivered."""


class Channel(Protocol):
    def send(self, phone: str, text: str, key: str) -> None: ...
