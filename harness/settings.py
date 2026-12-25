"""Reads .env from the project root. Real environment variables win."""
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent
ENV = ROOT / ".env"


def load_env(path: Path = ENV) -> dict:
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, eq, value = line.partition("=")
            if eq and not key.strip().startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    return {**values, **os.environ}


def save_line(path: Path, name: str, value: str):
    """Sets one name in .env and leaves the rest as it is. Only this user can read the file."""
    lines, new = path.read_text(encoding="utf-8").splitlines() if path.exists() else [], f"{name}={value}"
    at = [i for i, line in enumerate(lines) if line.partition("=")[0].strip() == name]
    for i in at:
        lines[i] = new
    if not at:
        lines.append(new)
    temp = path.with_name(path.name + ".new")
    with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(temp, path)
