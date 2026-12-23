"""One program at a time may own a set of data. The system frees the lock even after a crash, so the lock file itself is never deleted."""
import fcntl
from contextlib import contextmanager
from pathlib import Path


class AlreadyRunning(Exception):
    pass


@contextmanager
def only_one(path: Path):
    """Holds `<path>.lock`, or says who is in the way."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(f"{path}.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AlreadyRunning(f"Another program is already running with {path}. Stop it first.") from None
        yield
