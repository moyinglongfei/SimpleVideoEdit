import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

_UNREAD = object()


@dataclass
class ToolCheck:
    backend: httpx.AsyncClient
    path: str
    compare: Callable[[Any, Any, bool], dict | None] | None = None
    delivered: Any = field(default=_UNREAD, init=False)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)

    async def read(self, *, full: bool = False) -> tuple[Any, dict | None]:
        async with self.lock:
            response = await self.backend.get(self.path, timeout=4)
            response.raise_for_status()
            current = response.json()
            previous = self.delivered
            if self.compare is not None:
                update = self.compare(None if previous is _UNREAD else previous, current, full)
            elif full or previous is _UNREAD:
                update = {"kind": "snapshot", "data": current}
            elif previous != current:
                update = {"kind": "changes", "before": previous, "after": current}
            else:
                update = None
            self.delivered = current
            return current, update


class ToolNotifications:
    def __init__(self, backend: httpx.AsyncClient) -> None:
        self.backend = backend
        self.checks: dict[str, ToolCheck] = {}

    def mount(self, key: str, path: str, *, compare: Callable[[Any, Any, bool], dict | None] | None = None) -> ToolCheck:
        if key in self.checks:
            raise ValueError(f"Tool notification is already mounted: {key}")
        check = ToolCheck(self.backend, path, compare)
        self.checks[key] = check
        return check

    async def before_tool(self, *, full: str | None = None) -> tuple[dict[str, Any], dict[str, dict]]:
        async def read(key: str, check: ToolCheck) -> tuple[Any, dict | None] | None:
            try:
                return await check.read(full=key == full)
            except (httpx.HTTPError, ValueError):
                return None

        mounted = list(self.checks.items())
        results = await asyncio.gather(*(read(key, check) for key, check in mounted))
        snapshots, updates = {}, {}
        for (key, _), result in zip(mounted, results):
            if result is not None:
                snapshots[key], update = result
                if update is not None:
                    updates[key] = update
        return snapshots, updates
