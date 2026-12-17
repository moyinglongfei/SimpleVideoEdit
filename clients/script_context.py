import asyncio
import json
from contextlib import suppress

import httpx
from anyio import BrokenResourceError, ClosedResourceError
from mcp.server import ServerRequestContext
from mcp.server.session import ServerSession
from mcp.server.subscriptions import InMemorySubscriptionBus, ListenHandler, ResourceUpdated
from mcp.shared.exceptions import MCPError
from mcp.types import (
    EmptyResult, ListResourcesResult, PaginatedRequestParams, ReadResourceRequestParams, ReadResourceResult,
    Resource, SubscribeRequestParams, TextResourceContents, UnsubscribeRequestParams,
)

from database.repositories.pr_project_revisions import _diff
from tools.common.read_script_context import NAME as SCRIPT_TOOL


SCRIPT_URI = "simple-video-edit://workspace/scripts"


def _indexed(projects: dict) -> dict:
    def item_tree(item: dict) -> dict:
        scene = item.get("scene_layout")
        if scene is None:
            return item
        return {**item, "scene_layout": {**scene, "layouts": {str(layout["layer_order"]): layout for layout in scene["layouts"]}}}

    def script_tree(script: dict) -> dict:
        return {**script, "chapters": {
            chapter["chapter_id"]: {**chapter, "items": {item["script_item_id"]: item_tree(item) for item in chapter["items"]}}
            for chapter in script["chapters"]
        }}

    return {host: {**scope, "scripts": {script["script_id"]: script_tree(script) for script in scope["scripts"]}}
            for host, scope in projects.items()}


def _changes(previous: dict, current: dict) -> list[dict]:
    return _diff(_indexed(previous), _indexed(current)) if previous != current else []


def script_plan_changed(update: dict) -> bool:
    return update["kind"] == "snapshot" or any(
        len(change["path"]) != 8 or change["path"][-1] not in {"audio_element_ids", "other_element_ids"}
        for change in update["changes"]
    )


class ScriptContext:
    def __init__(self, backend: httpx.AsyncClient) -> None:
        self.backend = backend
        self.bus = InMemorySubscriptionBus()
        self.listen = ListenHandler(self.bus)
        self.legacy_session: ServerSession | None = None
        self.resource_seen: dict | None = None
        self.delivered: dict | None = None
        self.lock = asyncio.Lock()

    async def _read(self) -> dict:
        response = await self.backend.get("api/workspace/scripts", timeout=4)
        response.raise_for_status()
        return response.json()

    async def context_for_tool(self, *, full: bool = False) -> tuple[dict, dict | None]:
        """按工具会话送达的上下文计算变化。"""
        async with self.lock:
            current = await self._read()
            previous = self.delivered
            self.delivered = current
        if full or (previous is None and any(scope["scripts"] for scope in current.values())):
            return current, {"kind": "snapshot", "projects": current}
        has_scripts = any(scope["scripts"] for projects in (previous or {}, current) for scope in projects.values())
        changes = _changes(previous, current) if previous is not None and has_scripts else []
        return current, {"kind": "changes", "changes": changes} if changes else None

    def remember_write(self, baseline: dict | None, result: dict, *, created: bool) -> None:
        """记录 Agent 自己已经拿到的脚本结果。"""
        host = result.get("project_type")
        if baseline is None or self.delivered is not baseline or host not in baseline:
            return
        scope = baseline[host]
        if scope["project_id"] != result.get("project_id"):
            return
        script_id = result["script_id"]
        script = {key: value for key, value in result.items() if key != "script_item_id"}
        scripts = [item if item["script_id"] != script_id else script for item in scope["scripts"]]
        if created:
            scripts = [script, *(item for item in scripts if item["script_id"] != script_id)]
        self.delivered = {**baseline, host: {**scope, "scripts": scripts,
                                           "script_id": script_id if created else scope["script_id"]}}

    def remember_layout(self, baseline: dict | None, result: dict) -> None:
        if baseline is None or self.delivered is not baseline:
            return
        scene = result["scene_layout"]
        scene_id = scene["scene_layout_id"]

        def update_item(item: dict) -> dict:
            if item["script_item_id"] == result["script_item_id"] or item.get("scene_layout_id") == scene_id:
                return {**item, "scene_layout_id": scene_id, "scene_layout": scene}
            return item

        self.delivered = {
            host: {**scope, "scripts": [
                {**script, "chapters": [
                    {**chapter, "items": [update_item(item) for item in chapter["items"]]}
                    for chapter in script["chapters"]
                ]}
                for script in scope["scripts"]
            ]}
            for host, scope in baseline.items()
        }

    async def list_resources(self, _: ServerRequestContext, _params: PaginatedRequestParams | None) -> ListResourcesResult:
        return ListResourcesResult(resources=[Resource(uri=SCRIPT_URI, name="workspace_scripts", mime_type="application/json",
                                                       description="当前工作间的 PR、AE 脚本、条目和画面布局。")])

    async def read_resource(self, _: ServerRequestContext, params: ReadResourceRequestParams) -> ReadResourceResult:
        self._check_uri(str(params.uri))
        try:
            async with self.lock:
                current = await self._read()
                previous = self.resource_seen
                self.resource_seen = current
        except (httpx.HTTPError, ValueError) as error:
            raise MCPError(-32603, "暂时无法读取工作间脚本。") from error
        payload = {"projects": current, "changes": _changes(previous, current) if previous is not None else []}
        return ReadResourceResult(contents=[TextResourceContents(uri=SCRIPT_URI, mime_type="application/json",
                                                                  text=json.dumps(payload, ensure_ascii=False))])

    @staticmethod
    def _check_uri(uri: str) -> None:
        if uri != SCRIPT_URI:
            raise MCPError(-32002, "找不到指定的脚本资源。")

    async def subscribe(self, ctx: ServerRequestContext, params: SubscribeRequestParams) -> EmptyResult:
        self._check_uri(str(params.uri))
        self.legacy_session = ctx.session
        return EmptyResult()

    async def unsubscribe(self, _: ServerRequestContext, params: UnsubscribeRequestParams) -> EmptyResult:
        self._check_uri(str(params.uri))
        self.legacy_session = None
        return EmptyResult()

    async def watch(self) -> None:
        """接收 FastAPI 提交信号，并向已订阅资源的客户端发布更新。"""
        previous = None
        while True:
            try:
                async with self.backend.stream("GET", "api/events", timeout=httpx.Timeout(25, connect=3)) as stream:
                    stream.raise_for_status()
                    async for line in stream.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        resources = json.loads(line[6:])
                        if not any(key in {"*", "workspace"} or key.startswith(("scripts:", "layout:", "project:"))
                                   for key in resources):
                            continue
                        current = await self._read()
                        if current != previous:
                            previous = current
                            await self.bus.publish(ResourceUpdated(SCRIPT_URI))
                            if (session := self.legacy_session) is not None:
                                with suppress(BrokenResourceError, ClosedResourceError):
                                    await session.send_resource_updated(SCRIPT_URI)
            except (httpx.HTTPError, ValueError):
                await asyncio.sleep(1)
