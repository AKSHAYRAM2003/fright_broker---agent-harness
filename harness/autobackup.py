"""Makes a backup every day while the app runs, and copies it to a second place when BACKUP_TO in .env names one.

Nobody has to remember it. When it does not work the owner is told on the dashboard, because a backup that quietly stopped is found out
on the day it is needed.
"""
import logging
import os
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from . import backup
from .memory.lock import AlreadyRunning

log = logging.getLogger("harness.autobackup")
EVERY, TOO_OLD = timedelta(days=1), timedelta(days=2)
LOOK = 15 * 60  # seconds between looks, so a failure is tried again soon
KEEP = backup.KEEP


class AutoBackup:
    def __init__(self, data: Path, second: Optional[Path] = None, now: Callable[[], datetime] = lambda: datetime.now(timezone.utc), encrypted: bool = False):
        """`encrypted` says that the data is. A backup from before that is then too old, and is never copied to the second place."""
        self.encrypted = encrypted
        self.data, self.second, self.now = Path(data), Path(second).expanduser() if second else None, now
        self.folder = self.data / "backups"
        self.since, self.failed, self.second_failed = now(), None, None
        self._stop, self._thread = threading.Event(), None

    # --- running ----------------------------------------------------------
    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._work, name="backups", daemon=True)
        self._thread.start()

    def stop(self, seconds: float = 10):
        """A backup cut off here leaves nothing half-made: it gets its name only when it is complete."""
        self._stop.set()
        if self._thread:
            self._thread.join(seconds)

    def _work(self):
        while not self._stop.is_set():
            self.look()
            self._stop.wait(LOOK)

    def look(self):
        """Makes and copies a backup if one is due. Never raises."""
        try:
            newest = self._newest()
            if not newest or self._plain(newest) or self.now() - backup.made_at(newest) >= EVERY:
                newest = backup.create(self.data, keep=KEEP)
            bad = backup.damaged(newest)
            self.failed = f"The app's data is damaged ({', '.join(bad)}). Earlier good backups are kept. Do not delete anything, and get help." if bad else None
        except AlreadyRunning:  # somebody is making one by hand
            return
        except Exception as e:
            self.failed = f"No backup could be made: {_why(e)} It is tried again every 15 minutes."
            log.error("backup failed: %s", type(e).__name__)
        if self.second:
            try:
                self._copy_over()
                self.second_failed = None
            except Exception as e:
                self.second_failed = f"The second backup copy could not be saved: {_why(e)}"
                log.error("second backup failed: %s", type(e).__name__)

    def _newest(self, good: bool = False) -> Optional[Path]:
        return next((b for b in reversed(backup.listed(self.folder)) if not good or not backup.damaged(b)), None)

    def _plain(self, made: Path) -> bool:
        return self.encrypted and not backup.damaged(made) and not backup.encrypted(made)

    def _copy_over(self):
        if not self.second.is_dir():  # not made here: an unplugged disk would become an ordinary folder on this one
            raise backup.BackupError("the folder in BACKUP_TO is not there. Is the disk plugged in?")
        if self.second.resolve() == self.folder.resolve():
            raise backup.BackupError("BACKUP_TO is the same folder as the first copy")
        made = self._newest(good=True)
        if not made or self._plain(made) or (self.second / made.name).exists():
            return
        part = self.second / f"{backup.PARTIAL}{made.name}"
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(made, part)
        for p in (part, *part.rglob("*")):
            p.chmod(0o700 if p.is_dir() else 0o600)
        if problems := backup.check(part):
            shutil.rmtree(part)
            raise backup.BackupError(f"the copy came out damaged ({'; '.join(problems)})")
        part.rename(self.second / made.name)
        backup.prune(self.second, KEEP)

    # --- telling ----------------------------------------------------------
    def problems(self) -> list[str]:
        found, good = [p for p in (self.failed, self.second_failed) if p], self._newest(good=True)
        old = self.now() - (backup.made_at(good) if good else self.since)
        if not self.failed and old > TOO_OLD:
            found.append(f"There has been no good backup for {old.days} days.")
        return found

    def state(self) -> dict:
        good = self._newest(good=True)
        return {"last": backup.made_at(good).isoformat(timespec="seconds") if good else None, "second": bool(self.second) and not self.second_failed,
                "same_disk": self._same_disk()}

    def _same_disk(self) -> bool:
        try:
            return not self.second or os.stat(self.second).st_dev == os.stat(self.data).st_dev
        except OSError:
            return False


def _why(e: Exception) -> str:
    why = str(e) if isinstance(e, backup.BackupError) else e.strerror if isinstance(e, OSError) and e.strerror else type(e).__name__
    return why if why[-1] in ".?" else why + "."
