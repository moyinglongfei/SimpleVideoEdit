import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress
from threading import Lock


_lock = Lock()
_listeners: set[tuple[asyncio.Event, asyncio.AbstractEventLoop]] = set()


def notify_scripts_changed() -> None:
    """在数据库提交后唤醒脚本订阅者。"""
    with _lock:
        for event, loop in _listeners:
            with suppress(RuntimeError):
                loop.call_soon_threadsafe(event.set)


async def script_events() -> AsyncIterator[str]:
    changed = asyncio.Event()
    listener = (changed, asyncio.get_running_loop())
    with _lock:
        _listeners.add(listener)
    try:
        yield "retry: 500\nevent: scripts\ndata: {}\n\n"
        deadline = listener[1].time() + 15
        with suppress(TimeoutError):
            while True:
                async with asyncio.timeout_at(deadline):
                    await changed.wait()
                changed.clear()
                yield "event: scripts\ndata: {}\n\n"
    finally:
        with _lock:
            _listeners.discard(listener)
