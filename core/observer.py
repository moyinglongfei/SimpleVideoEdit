import asyncio
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress
from contextvars import Context

from database.connection import DatabaseError
from exceptions import AfterEffectsError, PremiereError

from .operations import Lane, operation_queue


class HostObserver:
    def __init__(self, name: str, lane: Lane, sample: Callable[[int, tuple | None, float], tuple[tuple | None, float, float | None]]):
        self.name = name
        self.lane = lane
        self.sample = sample
        self.loop: asyncio.AbstractEventLoop | None = None
        self.pid: int | None = None
        self.stop_event: asyncio.Event | None = None
        self.tasks: set[asyncio.Task] = set()

    @asynccontextmanager
    async def lifespan(self):
        self.loop = asyncio.get_running_loop()
        try:
            yield
        finally:
            self.loop = None
            self._set_pid(None)
            await asyncio.gather(*self.tasks)

    def set_pid(self, pid: int | None) -> None:
        if (loop := self.loop) is not None:
            loop.call_soon_threadsafe(self._set_pid, pid, context=Context())

    def _set_pid(self, pid: int | None) -> None:
        if pid == self.pid or (pid is not None and self.loop is None):
            return
        if self.stop_event is not None:
            self.stop_event.set()
        self.pid = pid
        if pid is not None:
            self.stop_event = asyncio.Event()
            task = asyncio.create_task(self._observe(pid, self.stop_event), name=self.name)
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)

    async def _observe(self, pid: int, stop: asyncio.Event) -> None:
        previous, scanned = None, 0.0
        try:
            while not stop.is_set():
                interval = 0.8
                if operation_queue.idle(self.lane):
                    try:
                        job = operation_queue.submit(
                            self.name, lambda: self.sample(pid, previous, scanned) if not stop.is_set() else (None, 0, None),
                            lane=self.lane, source="observer",
                        )
                        previous, scanned, interval = await job.wait()
                    except (PremiereError, AfterEffectsError, OSError, DatabaseError):
                        logging.getLogger(__name__).debug("工程观察暂时不可用：%s", self.name, exc_info=True)
                if interval is None:
                    return
                with suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=interval)
        finally:
            if self.stop_event is stop:
                self.pid = None
                self.stop_event = None
