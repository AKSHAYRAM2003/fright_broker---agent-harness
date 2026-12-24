"""Keeps a short list of what went wrong inside the app: when, what kind and where in the code. Never the message, which can hold a person's data."""
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOGGERS = ("harness", "uvicorn.error")
AGAIN, KEPT, MOST = timedelta(minutes=10), timedelta(days=7), 200


class ErrorLog(logging.Handler):
    def __init__(self, path: Path, now=lambda: datetime.now(timezone.utc)):
        super().__init__(logging.ERROR)
        self.path, self.now, self._last, self._writing = Path(path), now, {}, threading.Lock()

    def start(self):
        for name in LOGGERS:
            logging.getLogger(name).addHandler(self)

    def stop(self):
        for name in LOGGERS:
            logging.getLogger(name).removeHandler(self)

    def emit(self, record: logging.LogRecord):
        try:
            what, at = _place(record), self.now()
            with self._writing:
                if what in self._last and at - self._last[what] < AGAIN:  # the same thing is tried again every few seconds
                    return
                self._last[what] = at
                lines = [*self._lines(), {"at": at.isoformat(timespec="seconds"), "what": what}][-MOST:]
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temp = self.path.with_name(self.path.name + ".new")
                with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                    f.writelines(json.dumps(x) + "\n" for x in lines)
                os.replace(temp, self.path)
        except Exception:  # writing down an error must never cause another
            pass

    def _lines(self) -> list[dict]:
        try:
            found = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]
        except (OSError, ValueError):
            return []
        return [x for x in found if self.now() - datetime.fromisoformat(x["at"]) < KEPT]

    def recent(self, most: int = 10) -> list[dict]:
        """Newest first."""
        return self._lines()[::-1][:most]


def _place(record: logging.LogRecord) -> str:
    kind, _, trace = record.exc_info if isinstance(record.exc_info, tuple) else (None, None, None)
    if not kind:
        return f"{record.name} ({record.filename}:{record.lineno})"
    ours, at = None, trace
    while at:
        name = at.tb_frame.f_code.co_filename
        last = f"{Path(name).name}:{at.tb_lineno}"
        ours = last if "site-packages" not in name and "/lib/python" not in name else ours
        at = at.tb_next
    return f"{kind.__name__} in {ours or last if trace else record.filename}"
