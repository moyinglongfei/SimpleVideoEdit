import asyncio
import json
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import Any

import httpx
from anyio import BrokenResourceError, ClosedResourceError
from mcp.server import ServerRequestContext
from mcp.server.session import ServerSession
from mcp.server.subscriptions import InMemorySubscriptionBus, ListenHandler, ResourceUpdated
from mcp.shared.exceptions import MCPError
from mcp.types import (
    EmptyResult, ListResourcesResult, LoggingLevel, PaginatedRequestParams, ReadResourceRequestParams,
    ReadResourceResult, Resource, SetLevelRequestParams, SubscribeRequestParams, TextResourceContents,
    UnsubscribeRequestParams,
)

BATCH_STATUS_TOOL = "get_batch_status"
TERMINAL_BATCH_STATES = {"completed", "failed"}
_LOG_LEVELS = ("debug", "info", "notice", "warning", "error", "critical", "alert", "emergency")
_UNREAD = object()


@dataclass
class _MountedResource:
    resource: Resource
    path: str
    resource_keys: tuple[str, ...]
    format_content: Callable[[Any, Any], Any] | None
    snapshot: Any = field(default=_UNREAD, init=False)
    last_read: Any = field(default=None, init=False)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)
    legacy_session: ServerSession | None = field(default=None, init=False)


async def report_progress(ctx: ServerRequestContext, step: int, message: str) -> None:
    with suppress(BrokenResourceError, ClosedResourceError):
        await ctx.session.report_progress(step, message=message)


class Notifications:
    def __init__(self, backend: httpx.AsyncClient) -> None:
        self.backend = backend
        self.resources: dict[str, _MountedResource] = {}
        self.bus = InMemorySubscriptionBus()
        self.listen = ListenHandler(self.bus)
        self.log_level: LoggingLevel = "info"
        self.batch_watchers: set[asyncio.Task[None]] = set()

    def mount(self, resource: Resource, path: str, *, resource_keys: tuple[str, ...],
              format_content: Callable[[Any, Any], Any] | None = None) -> None:
        uri = str(resource.uri)
        if uri in self.resources:
            raise ValueError(f"MCP resource is already mounted: {uri}")
        self.resources[uri] = _MountedResource(resource, path, resource_keys, format_content)

    @asynccontextmanager
    async def lifespan(self):
        resource_watcher = asyncio.create_task(self.watch_resources(), name="mcp-resource-updates")
        try:
            yield
        finally:
            running = (resource_watcher, *self.batch_watchers)
            for watcher in running:
                watcher.cancel()
            await asyncio.gather(*running, return_exceptions=True)

    async def set_logging_level(self, _: ServerRequestContext, params: SetLevelRequestParams) -> EmptyResult:
        self.log_level = params.level
        return EmptyResult()

    def track_batch(self, ctx: ServerRequestContext, task_id: str, *, ae: bool = False) -> None:
        # 新版协议的日志绑定到尚未结束的请求，后台任务的完成状态可直接查询。
        if ctx.protocol_version < "2026-07-28":
            watcher = asyncio.create_task(self.watch_batch(task_id, ctx.session, ae=ae))
            self.batch_watchers.add(watcher)
            watcher.add_done_callback(self.batch_watchers.discard)

    async def watch_operation(self, ctx: ServerRequestContext, operation_id: str) -> None:
        queued_reported = False
        while True:
            try:
                response = await self.backend.get("api/premiere-queue", timeout=3)
                response.raise_for_status()
                queue = response.json()
                for lane in queue.values():
                    if any(job["operation_id"] == operation_id for job in lane["running"]):
                        await report_progress(ctx, 2, "任务正在执行。")
                        return
                    for job in lane["pending"]:
                        if job["operation_id"] == operation_id and not queued_reported:
                            await report_progress(ctx, 1, f"任务正在排队，当前待办位置 {job['position']}。")
                            queued_reported = True
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                return
            await asyncio.sleep(0.5)

    async def watch_batch(self, task_id: str, session: ServerSession, *, ae: bool = False) -> None:
        while True:
            await asyncio.sleep(1)
            try:
                response = await self.backend.get(f"api/batch-tasks/{task_id}", timeout=4)
                if response.status_code == 404:
                    state = {"task_id": task_id, "status": "unavailable"}
                    break
                if response.is_success:
                    task = response.json()
                    if isinstance(task, dict) and task.get("status") in TERMINAL_BATCH_STATES:
                        state = {key: task[key] for key in ("task_id", "status", "processed_steps", "total_steps")}
                        break
            except (httpx.RequestError, ValueError):
                continue
        level: LoggingLevel = "notice" if state["status"] == "completed" else "warning"
        if _LOG_LEVELS.index(level) >= _LOG_LEVELS.index(self.log_level):
            with suppress(BrokenResourceError, ClosedResourceError):
                await session.send_log_message(level, {**state, "event": "ae_batch_finished" if ae else "premiere_batch_finished",
                                                       "status_tool": BATCH_STATUS_TOOL},
                                               logger="simple-video-edit.batch")

    async def list_resources(self, _: ServerRequestContext, _params: PaginatedRequestParams | None) -> ListResourcesResult:
        return ListResourcesResult(resources=[mount.resource for mount in self.resources.values()])

    async def read_resource(self, _: ServerRequestContext, params: ReadResourceRequestParams) -> ReadResourceResult:
        uri = str(params.uri)
        mount = self._resource(uri)
        try:
            async with mount.lock:
                current = await self._read(mount)
                payload = mount.format_content(mount.last_read, current) if mount.format_content else current
                mount.last_read = current
                if mount.snapshot is _UNREAD:
                    mount.snapshot = current
        except (httpx.HTTPError, ValueError) as error:
            raise MCPError(-32603, "暂时无法读取资源。") from error
        return ReadResourceResult(contents=[TextResourceContents(uri=uri, mime_type="application/json",
                                                                  text=json.dumps(payload, ensure_ascii=False))])

    async def _read(self, mount: _MountedResource) -> Any:
        response = await self.backend.get(mount.path, timeout=4)
        response.raise_for_status()
        return response.json()

    def _resource(self, uri: str) -> _MountedResource:
        mount = self.resources.get(uri)
        if mount is None:
            raise MCPError(-32002, "找不到指定的资源。")
        return mount

    async def subscribe(self, ctx: ServerRequestContext, params: SubscribeRequestParams) -> EmptyResult:
        self._resource(str(params.uri)).legacy_session = ctx.session
        return EmptyResult()

    async def unsubscribe(self, _: ServerRequestContext, params: UnsubscribeRequestParams) -> EmptyResult:
        self._resource(str(params.uri)).legacy_session = None
        return EmptyResult()

    async def _publish_change(self, uri: str, mount: _MountedResource) -> bool:
        try:
            async with mount.lock:
                current = await self._read(mount)
                previous = mount.snapshot
                mount.snapshot = current
        except (httpx.HTTPError, ValueError):
            return False
        if previous is not _UNREAD and current != previous:
            await self.bus.publish(ResourceUpdated(uri))
            if (session := mount.legacy_session) is not None:
                with suppress(BrokenResourceError, ClosedResourceError):
                    await session.send_resource_updated(uri)
        return True

    async def watch_resources(self) -> None:
        while True:
            try:
                async with self.backend.stream("GET", "api/events", timeout=httpx.Timeout(25, connect=3)) as stream:
                    stream.raise_for_status()
                    async for line in stream.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        keys = json.loads(line[6:])
                        if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
                            continue
                        delivered = await asyncio.gather(*(
                            self._publish_change(uri, mount) for uri, mount in self.resources.items()
                            if "*" in keys or any(key == scope or key.startswith(scope + ":")
                                                  for key in keys for scope in mount.resource_keys)
                        ))
                        if not all(delivered):
                            break
            except (httpx.HTTPError, ValueError):
                pass
            await asyncio.sleep(1)
