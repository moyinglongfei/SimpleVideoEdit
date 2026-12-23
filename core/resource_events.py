import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from threading import Lock


_lock = Lock()
_closing = False
_listeners: set[tuple[asyncio.AbstractEventLoop, Callable[[tuple[str, ...] | None], None]]] = set()


def reopen_resource_events() -> None:
    global _closing
    with _lock:
        _closing = False


def close_resource_events() -> None:
    """通知所有 SSE 监听者立即结束，避免 Uvicorn 优雅关闭时卡死至超时。"""
    global _closing
    with _lock:
        _closing = True
        listeners = list(_listeners)
    for loop, enqueue in listeners:
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(enqueue, None)


def notify_resources(*resources: str) -> None:
    with _lock:
        if _closing:
            return
        listeners = list(_listeners)
    for loop, enqueue in listeners:
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(enqueue, resources)


async def resource_events() -> AsyncIterator[str]:
    changed = asyncio.Event()
    pending: set[str] = set()
    closing = False

    def enqueue(resources: tuple[str, ...] | None) -> None:
        nonlocal closing
        if resources is None:
            closing = True
        else:
            pending.update(resources)
        changed.set()

    listener = (asyncio.get_running_loop(), enqueue)
    with _lock:
        if _closing:
            return
        _listeners.add(listener)
    try:
        yield 'retry: 1000\nevent: resources\ndata: ["*"]\n\n'
        while not closing:
            try:
                await asyncio.wait_for(changed.wait(), 15)
            except TimeoutError:
                if closing:
                    break
                yield ": heartbeat\n\n"
                continue
            if closing:
                break
            await asyncio.sleep(0.05)
            if closing:
                break
            changed.clear()
            if not pending:
                continue
            payload = json.dumps(sorted(pending))
            pending.clear()
            yield f"event: resources\ndata: {payload}\n\n"
    finally:
        with _lock:
            _listeners.discard(listener)
