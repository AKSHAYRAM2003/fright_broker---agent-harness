"""Add or remove an AI provider's key. The key is never typed into a command, is saved only in .env, and never printed.

  python -m harness.keys                     which providers are set up, and whether each key works (free)
  python -m harness.keys set openrouter --copied   copy the key first; it is read from the clipboard (Mac)
  python -m harness.keys set openrouter            asks you to paste it; nothing shows while you paste
  python -m harness.keys remove openrouter   that provider's models are skipped from then on
"""
import argparse
import getpass
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .model.providers import PROVIDERS
from .settings import ROOT, load_env

ENV = ROOT / ".env"


def copied() -> str:
    try:
        return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError("The clipboard could not be read. Run the command again without --copied.") from None


def save(name: str, key: str, path: Path):
    p, key = PROVIDERS[name], key.strip()
    if key and not (key.startswith(p.key_starts) and re.fullmatch(r"[\w-]+", key)):
        raise ValueError(f"That does not look like a key from {name}: it should start with {p.key_starts} and be one line. Nothing was saved.")
    lines, new = path.read_text(encoding="utf-8").splitlines() if path.exists() else [], f"{p.key}={key}"
    at = [i for i, line in enumerate(lines) if line.partition("=")[0].strip() == p.key]
    for i in at:
        lines[i] = new
    if not at:
        lines.append(new)
    temp = path.with_name(path.name + ".new")
    with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(temp, path)


def check(p, key: str) -> str:
    if not key:
        return "not set up"
    try:
        with urlopen(Request(p.account_url, headers={"Authorization": f"Bearer {key}"}), timeout=20) as r:
            left = (json.load(r).get("data") or {}).get("limit_remaining")
            return "key works" + (f", ${left:.2f} left on its limit" if isinstance(left, (int, float)) else ", no spending limit on this key")
    except HTTPError as e:
        return "key was refused" if e.code in (401, 403) else f"could not check (error {e.code})"
    except (OSError, ValueError):
        return "could not check (no connection)"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", nargs="?", choices=["set", "remove"])
    p.add_argument("provider", nargs="?", choices=list(PROVIDERS))
    p.add_argument("--copied", action="store_true")
    a = p.parse_args(argv)
    if a.action and not a.provider:
        p.error(f"name a provider: {', '.join(PROVIDERS)}")
    try:
        if a.action:
            key = "" if a.action == "remove" else copied() if a.copied else getpass.getpass(f"Paste your {a.provider} key (nothing will show), then press Enter: ")
            if a.action == "set" and not key.strip():
                p.exit(2, "There was no key, so nothing changed. Copy the key and try again.\n")
            save(a.provider, key, ENV)
            print("Saved in .env." if key else "Removed from .env.")
    except ValueError as e:
        p.exit(2, f"{e}\n")
    env = load_env()
    for provider in PROVIDERS.values():
        print(f"  {provider.name}: {check(provider, env.get(provider.key, ''))}")


if __name__ == "__main__":
    main()
