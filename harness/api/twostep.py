"""The six digits an authenticator app shows (RFC 6238), and one-time recovery codes for when the phone is lost."""
import base64
import hashlib
import hmac
import io
import secrets
import struct
from datetime import datetime
from urllib.parse import quote, urlencode

STEP = 30  # seconds


def new_key() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _code(key: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(key), struct.pack(">Q", step), hashlib.sha1).digest()
    at = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[at:at + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def code_at(key: str, now: datetime) -> str:
    return _code(key, int(now.timestamp()) // STEP)


def matching_step(key: str, given: str, now: datetime, used: int) -> int:
    """The 30 seconds this code belongs to, or 0. One step either side is allowed for clocks that differ; one used before is not."""
    given, found = "".join(given.split()), 0
    for step in range(int(now.timestamp()) // STEP - 1, int(now.timestamp()) // STEP + 2):
        if hmac.compare_digest(_code(key, step).encode(), given.encode()) and step > used:
            found = step
    return found


def recovery_codes() -> list[str]:
    return [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(8)]


def for_app(key: str, email: str) -> dict:
    import segno
    uri = f"otpauth://totp/{quote(f'HappyFreight:{email}')}?{urlencode({'secret': key, 'issuer': 'HappyFreight'})}"
    out = io.BytesIO()
    segno.make(uri, error="m").save(out, kind="svg", xmldecl=False, svgns=True, scale=4, border=2)
    return {"key": key, "uri": uri, "qr": out.getvalue().decode()}
