import asyncio
import logging
from contextlib import suppress
from time import monotonic

from core.operations import operation_queue
from database.connection import DatabaseError
from exceptions import PremiereError

from ..adapters.index import backend_scope
from .crud import refresh_project, watch_state


def _observe(previous: tuple | None, scanned: float) -> tuple[tuple | None, float, float]:
    target = watch_state()
    if target is None:
        return None, scanned, 4
    version = tuple(int(part) for part in target["version"].split(".")[:2] if part.isdigit())
    signal = (target["project_id"], target["project_path"], target["counter"])
    if version and version < (25, 6) and (signal != previous or monotonic() - scanned >= 3):
        with backend_scope(selected="pymiere"):
            refresh_project(target)
        return signal, monotonic(), 0.8
    return previous, scanned, 0.8


async def observe_projects(stop: asyncio.Event) -> None:
    """后台监听主入口。轮询事件计数，并按信号或间隔同步工程。"""
    logger = logging.getLogger(__name__)
    previous = None
    scanned = 0.0
    while not stop.is_set():
        interval = 0.8
        if operation_queue.premiere_idle():
            try:
                job = operation_queue.submit("observe_project", lambda: _observe(previous, scanned), source="observer")
                previous, scanned, interval = await job.wait()
            except (PremiereError, OSError, DatabaseError):
                logger.debug("暂时无法同步 Premiere 工程", exc_info=True)
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)
