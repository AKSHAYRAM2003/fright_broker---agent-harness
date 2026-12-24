"""A pretend delivery receipt, so the whole flow can be tried without AI. The picture says it is practice, and what the practice
reader "reads" is hidden inside the file. The practice reader understands only these files; a real reader sees only the picture."""
import struct
import zlib
from pathlib import Path
from typing import Optional

from .base import Media

KINDS = ("clean", "damaged", "unclear")
MARK = b"HappyFreight practice receipt"
_ASSETS = Path(__file__).parent.parent / "assets"
_HEAD = 8 + 25  # signature and IHDR of a PNG


def make(kind: str, load: dict, vehicle: str, today: str) -> Media:
    text = "\n".join([
        "LORRY RECEIPT, delivery copy", "LR No PRACTICE 1", f"From: {load['origin']}  To: {load['destination']}", f"Vehicle {vehicle}",
        f"Damage / shortage if any: {'2 boxes broken' if kind == 'damaged' else 'NIL'}", f"Received on {today}", "[unclear]" if kind == "unclear" else "[receiver stamp]\n[receiver signature]", "[no remarks]"])
    body = MARK + b"\0" + text.encode()
    chunk = struct.pack(">I", len(body)) + b"prAc" + body + struct.pack(">I", zlib.crc32(b"prAc" + body))
    png = (_ASSETS / f"practice_{kind}.png").read_bytes()
    return Media("image", "image/png", png[:_HEAD] + chunk + png[_HEAD:])


def read(content: bytes) -> Optional[str]:
    if content[_HEAD + 4:_HEAD + 8] != b"prAc" or not content[_HEAD + 8:].startswith(MARK + b"\0"):
        return None
    size, = struct.unpack(">I", content[_HEAD:_HEAD + 4])
    return content[_HEAD + 8 + len(MARK) + 1:_HEAD + 8 + size].decode()
