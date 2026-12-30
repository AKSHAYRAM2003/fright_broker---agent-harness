"""One background worker per broker. It is the only part that runs the agent and sends messages; the API just saves what people did and wakes it."""
import fcntl
import logging
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from ..memory.lock import AlreadyRunning
from ..memory.store import Store
from ..runtime import inbox
from ..runtime.harness import Harness

log = logging.getLogger("harness.worker")
EVERY = 2  # seconds between looks for reminders and retries
STUCK = 15 * 60  # one round never takes this long, even with slow AI answers


class Worker:
    def __init__(self, db: Path, build: Callable[[Store], Harness], clock, vault=None, channel: Optional[Callable] = None):
        """`channel` says what to send with. Asked before every round, because the broker can connect or disconnect WhatsApp at any time."""
        self.db, self.build, self.clock, self.vault, self.channel = db, build, clock, vault, channel
        self.harness = self.problem = self.failed = None
        self.asked = self.done = 0
        self.stopping = False
        self.began = None  # when the round now going on started
        self.changed = threading.Condition()
        self.thread = threading.Thread(target=self._work, name=f"worker-{db.stem}", daemon=True)

    def start(self):
        self.thread.start()
        with self.changed:
            self.changed.wait_for(lambda: self.harness or self.failed)
        if self.failed:
            raise self.failed

    def wake(self) -> int:
        with self.changed:
            self.asked += 1
            self.changed.notify_all()
            return self.asked

    def settle(self, seconds: float = 20):
        """Waits until everything due now is done."""
        ticket = self.wake()
        with self.changed:
            if not self.changed.wait_for(lambda: self.done >= ticket, seconds):
                raise TimeoutError("The worker is still busy.")

    def trouble(self) -> Optional[str]:
        began = self.began
        if self.thread.is_alive() and began and time.monotonic() - began > STUCK:
            return "The agent has been busy with one thing for too long. Please start the app again."
        return self.problem or (None if self.thread.is_alive() else "The agent is not running. Please start the app again.")

    def stop(self, seconds: float = 5):
        """Stopping in the middle of an AI answer is safe: everything needed to continue is saved."""
        with self.changed:
            self.stopping = True
            self.changed.notify_all()
        self.thread.join(seconds)

    def _work(self):
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with open(f"{self.db}.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # freed by the system even after a crash
                store = Store(self.db, self.clock, vault=self.vault)
                harness = self.build(store)
            except Exception as e:
                e = AlreadyRunning(f"Another program is already running {self.db.name}.") if isinstance(e, BlockingIOError) else e
                with self.changed:
                    self.failed = e
                    self.changed.notify_all()
                return
            with self.changed:
                self.harness = harness
                self.changed.notify_all()
            while not self.stopping:
                ticket, self.began = self.asked, time.monotonic()
                try:
                    if self.channel:
                        harness.channel = self.channel()
                    if getattr(harness.channel, "number_id", None):
                        inbox.process(harness)
                    harness.run()
                    self.problem = None
                except Exception as e:
                    log.exception("worker %s", self.db.stem)
                    self.problem = f"The agent stopped ({type(e).__name__}) and will keep trying."
                self.began = None
                with self.changed:
                    self.done = ticket
                    self.changed.notify_all()
                    self.changed.wait_for(lambda: self.stopping or self.asked > ticket, EVERY)
            store.close()


class Workers:
    def __init__(self, folder: Path, build, clock, vault=None, channel: Optional[Callable] = None):
        self.folder, self.build, self.clock, self.vault, self.channel = folder, build, clock, vault, channel
        self.running: dict[str, Worker] = {}

    def path(self, broker_id: str) -> Path:
        return self.folder / f"{broker_id}.db"

    def start(self, broker_id: str):
        worker = Worker(self.path(broker_id), self.build, self.clock, self.vault, self.channel and (lambda: self.channel(broker_id)))
        worker.start()
        self.running[broker_id] = worker

    def all(self) -> list[Worker]:
        return list(self.running.values())

    def stop(self):
        for w in self.all():
            w.stop()
        self.running.clear()
