"""Lets one new business sign up. The code is shown once, works once, and then or after some days is useless.

  python -m harness.invite              a code for 7 days
  python -m harness.invite --days 2     for 2 days
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .api.accounts import Accounts
from .settings import ROOT

MAX_DAYS = 30


def main(argv: Optional[list[str]] = None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--data", type=Path, default=ROOT / "data" / "app")
    a = p.parse_args(argv)
    if not 1 <= a.days <= MAX_DAYS:
        p.error(f"--days must be 1 to {MAX_DAYS}")
    code = Accounts(a.data / "accounts.db", lambda: datetime.now(timezone.utc)).new_invite(timedelta(days=a.days))
    print(f"Invite code, for one business, within {a.days} days. It is not shown again:\n\n  {code}\n\nThey enter it on the sign-up page.")


if __name__ == "__main__":
    main()
