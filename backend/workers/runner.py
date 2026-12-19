"""A minimal in-process job queue: one background thread per worker, jobs keyed by video."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import queue
import threading

logger = logging.getLogger(__name__)

QUEUED = "queued"
RUNNING = "running"
FINISHED = "finished"
FAILED = "failed"


@dataclass
class JobState:
    status: str
    queued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    # Items this job works on, and how many of them are done (succeeded or failed).
    total: int | None = None
    done: int = 0

    @property
    def percent(self) -> float | None:
        if not self.total:
            return None
        return round(100 * self.done / self.total, 1)


class Worker:
    """Runs submitted jobs in order on one daemon thread.

    A key (a video) can be queued or running only once at a time. The last state
    of each key is kept in memory for status checks; it is lost on restart.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self._queue: queue.Queue[tuple[str, Callable[[], None]]] = queue.Queue()
        self._states: dict[str, JobState] = {}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def submit(self, key: str, job: Callable[[], None]) -> bool:
        """Queue the job; False if a job for this key is already queued or running."""
        with self._lock:
            current = self._states.get(key)
            if current is not None and current.status in (QUEUED, RUNNING):
                return False
            self._states[key] = JobState(status=QUEUED)
            self._queue.put((key, job))
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name=f"worker-{self.name}", daemon=True)
                self._thread.start()
        logger.info("event=job_queued worker=%s key=%s", self.name, key)
        return True

    def state(self, key: str) -> JobState | None:
        with self._lock:
            return self._states.get(key)

    def set_total(self, key: str, total: int) -> None:
        self._set(key, total=total, done=0)

    def add_done(self, key: str, count: int = 1) -> None:
        with self._lock:
            self._states[key].done += count

    def _run(self) -> None:
        while True:
            key, job = self._queue.get()
            self._set(key, status=RUNNING, started_at=datetime.now(timezone.utc))
            logger.info("event=job_started worker=%s key=%s", self.name, key)
            try:
                job()
            except Exception as exc:
                logger.exception("event=job_failed worker=%s key=%s", self.name, key)
                self._set(key, status=FAILED, finished_at=datetime.now(timezone.utc), error=str(exc))
            else:
                logger.info("event=job_finished worker=%s key=%s", self.name, key)
                self._set(key, status=FINISHED, finished_at=datetime.now(timezone.utc))
            finally:
                self._queue.task_done()

    def _set(self, key: str, **changes) -> None:
        with self._lock:
            state = self._states[key]
            for name, value in changes.items():
                setattr(state, name, value)
