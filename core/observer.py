import asyncio
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress
from contextvars import Context
from dataclasses import dataclass

from database.connection import DatabaseError
from exceptions import AfterEffectsError, PremiereError

from .operations import Lane, operation_queue
from .resource_events import notify_resources


@dataclass(frozen=True)
class HostTimeline:
    id: str | int
    name: str
    project_path: str | None


class HostObserver:
    def __init__(self, name: str, lane: Lane, sample: Callable[[int, tuple | None, float], tuple[tuple | None, float | None]],
                 detect_pid: Callable[[], int | None]):
        self.name = name
        self.lane = lane
        self.sample = sample
        self.detect_pid = detect_pid
        self.timeline: HostTimeline | None = None
        self.bridge_ready: bool | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.pid: int | None = None
        self.stop_event: asyncio.Event | None = None
        self.tasks: set[asyncio.Task] = set()

    @asynccontextmanager
    async def lifespan(self):
        self.loop = asyncio.get_running_loop()
        discovery = asyncio.create_task(self._discover_process())
        try:
            yield
        finally:
            self.loop = None
            discovery.cancel()
            with suppress(asyncio.CancelledError):
                await discovery
            self._set_pid(None)
            await asyncio.gather(*self.tasks)

    async def _discover_process(self) -> None:
        while True:
            if self.pid is None:
                try:
                    pid = await asyncio.to_thread(self.detect_pid)
                except (AfterEffectsError, PremiereError, OSError):
                    pid = None
                if self.pid is None:
                    self._set_pid(pid)
            await asyncio.sleep(4)

    def report_state(self, pid: int, timeline: HostTimeline | None, *, bridge_ready: bool) -> None:
        if (loop := self.loop) is not None:
            loop.call_soon_threadsafe(self._update_state, pid, timeline, bridge_ready, context=Context())

    def _update_state(self, pid: int | None, timeline: HostTimeline | None, bridge_ready: bool | None) -> None:
        if self.pid == pid and (self.timeline, self.bridge_ready) != (timeline, bridge_ready):
            self.timeline, self.bridge_ready = timeline, bridge_ready
            notify_resources("host-timelines")

    def status(self) -> dict[str, bool | None]:
        return {"running": self.pid is not None, "bridge_ready": self.bridge_ready}

    def set_pid(self, pid: int | None) -> None:
        if (loop := self.loop) is not None:
            loop.call_soon_threadsafe(self._set_pid, pid, context=Context())

    def _set_pid(self, pid: int | None) -> None:
        if pid == self.pid or (pid is not None and self.loop is None):
            return
        if self.stop_event is not None:
            self.stop_event.set()
        self.pid = pid
        self.timeline = None
        self.bridge_ready = None
        notify_resources("host-timelines")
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
                self._set_pid(None)
                self.stop_event = None
