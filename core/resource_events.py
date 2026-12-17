import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from threading import Lock


_lock = Lock()
_listeners: set[tuple[asyncio.AbstractEventLoop, Callable[[tuple[str, ...]], None]]] = set()


def notify_resources(*resources: str) -> None:
    with _lock:
        for loop, enqueue in _listeners:
            with suppress(RuntimeError):
                loop.call_soon_threadsafe(enqueue, resources)


async def resource_events() -> AsyncIterator[str]:
    changed = asyncio.Event()
    pending = set()

    def enqueue(resources: tuple[str, ...]) -> None:
        pending.update(resources)
        changed.set()

    listener = (asyncio.get_running_loop(), enqueue)
    with _lock:
        _listeners.add(listener)
    try:
        yield 'retry: 1000\nevent: resources\ndata: ["*"]\n\n'
        while True:
            try:
                await asyncio.wait_for(changed.wait(), 15)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            await asyncio.sleep(0.05)
            changed.clear()
            payload = json.dumps(sorted(pending))
            pending.clear()
            yield f"event: resources\ndata: {payload}\n\n"
    finally:
        with _lock:
            _listeners.discard(listener)
