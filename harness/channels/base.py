from typing import Optional, Protocol


class ChannelError(Exception):
    """The message was definitely not delivered."""


class MaybeSent(Exception):
    """No clear answer: it may or may not have gone out. It must never be sent again without a person checking."""


class DownloadError(Exception):
    """A photo or voice note could not be fetched."""


class Channel(Protocol):
    """Two optional extras: `reply_window`, after which free text is no longer accepted, and `download(remote_id)` for media."""

    def send(self, phone: str, text: str, key: str) -> Optional[str]:
        """Returns the channel's own id for the message, if it has one. `key` is ours."""
