"""Reads .env from the project root. Real environment variables win."""
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent


def load_env(path: Path = ROOT / ".env") -> dict:
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, eq, value = line.partition("=")
            if eq and not key.strip().startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    return {**values, **os.environ}
