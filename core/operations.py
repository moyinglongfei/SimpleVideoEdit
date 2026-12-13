"""后端运行时调度 Premiere、After Effects 和本地任务。"""

import asyncio
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager
from contextvars import copy_context
from copy import deepcopy
from dataclasses import dataclass
from time import time_ns
from typing import Any, Literal
from uuid import UUID, uuid4

from database.models import utc_timestamp
from exceptions import PremiereError

Lane = Literal["premiere", "after_effects", "local"]
_CAPACITY: dict[Lane, int] = {"premiere": 1, "after_effects": 1, "local": 4}
OPERATION_ID_HEADER = "X-Premiere-Operation-ID"
OPERATION_ORDER_HEADER = "X-Premiere-Operation-Order"


@dataclass(frozen=True, slots=True)
class OperationHandle[T]:
    operation_id: UUID
    order: int
    result: asyncio.Future[T]

    async def wait(self) -> T:
        """客户端断开后，已接收的操作仍按顺序完成。"""
        return await asyncio.shield(self.result)


@dataclass(slots=True)
class _Operation:
    handle: OperationHandle[Any]
    name: str
    source: str
    submitted_at: str
    execute: Callable[[], Any]
    started_at: str | None = None

    def describe(self) -> dict[str, Any]:
        return {"operation_id": str(self.handle.operation_id), "name": self.name, "source": self.source,
                "submitted_at": self.submitted_at, "started_at": self.started_at}


class OperationQueue:
    def __init__(self) -> None:
        self._pending: dict[Lane, deque[_Operation]] = {lane: deque() for lane in _CAPACITY}
        self._running: dict[Lane, dict[UUID, _Operation]] = {lane: {} for lane in _CAPACITY}
        self._active: dict[UUID, OperationHandle[Any]] = {}
        self._host_executors: dict[Lane, ThreadPoolExecutor] = {}
        self._accepting = False
        self._last_order = 0
        self._publish_status()

    @asynccontextmanager
    async def lifespan(self):
        """关闭后端时等待所有已接收的任务完成。"""
        with ExitStack() as stack:
            self._host_executors = {
                lane: stack.enter_context(ThreadPoolExecutor(max_workers=capacity, thread_name_prefix=f"{lane}-operation"))
                for lane, capacity in _CAPACITY.items() if lane != "local"
            }
            self._accepting = True
            try:
                yield
            finally:
                self._accepting = False
                await asyncio.gather(*(job.wait() for job in self._active.values()), return_exceptions=True)
                self._host_executors.clear()

    def submit[T](
        self, name: str, execute: Callable[[], T], *, lane: Lane = "premiere", source: str = "tool",
        operation_id: UUID | None = None,
    ) -> OperationHandle[T]:
        """登记任务并立即返回句柄，各宿主的任务按登记顺序执行。"""
        if not self._accepting:
            raise PremiereError("operation_queue_unavailable", 503, "后端操作队列尚未启动或正在关闭。")
        key = operation_id or uuid4()
        if key in self._active:
            raise PremiereError("operation_already_submitted", 409, "该操作已提交，请查询队列。")
        result = asyncio.get_running_loop().create_future()
        result.add_done_callback(_observe_exception)
        self._last_order = max(self._last_order + 1, time_ns())
        handle = OperationHandle(key, self._last_order, result)
        context = copy_context()
        self._active[key] = handle
        self._pending[lane].append(_Operation(handle, name, source, utc_timestamp(), lambda: context.run(execute)))
        self._start_available(lane)
        return handle

    def premiere_idle(self) -> bool:
        return self.idle("premiere")

    def idle(self, lane: Lane) -> bool:
        return not (self._pending[lane] or self._running[lane])

    def status(self) -> dict[str, Any]:
        """读取已发布的队列快照，查询本身不占用执行通道。"""
        return deepcopy(self._status)

    def _publish_status(self) -> None:
        self._status = {
            lane: {
                "pending": [{**job.describe(), "position": position}
                            for position, job in enumerate(pending, 1)],
                "running": [job.describe() for job in self._running[lane].values()],
            }
            for lane, pending in self._pending.items()
        }

    def _start_available(self, lane: Lane) -> None:
        pending, running = self._pending[lane], self._running[lane]
        while pending and len(running) < _CAPACITY[lane]:
            job = pending.popleft()
            job.started_at = utc_timestamp()
            running[job.handle.operation_id] = job
            asyncio.create_task(self._execute(lane, job), name=job.name)
        self._publish_status()

    async def _execute(self, lane: Lane, job: _Operation) -> None:
        try:
            executor = self._host_executors.get(lane)
            result = await asyncio.get_running_loop().run_in_executor(executor, job.execute)
        except Exception as error:
            job.handle.result.set_exception(error)
        else:
            job.handle.result.set_result(result)
        finally:
            key = job.handle.operation_id
            del self._active[key]
            del self._running[lane][key]
            self._start_available(lane)


def _observe_exception(result: asyncio.Future[Any]) -> None:
    if not result.cancelled():
        result.exception()


operation_queue = OperationQueue()
