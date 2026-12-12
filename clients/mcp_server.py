import argparse
import asyncio
import json
import logging
from collections.abc import Sequence
from contextlib import asynccontextmanager, suppress
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx
from anyio import BrokenResourceError, ClosedResourceError
from mcp.server import Server, ServerRequestContext
from mcp.server.session import ServerSession
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequestParams, CallToolResult, EmptyResult, ImageContent, ListToolsResult, LoggingLevel, PaginatedRequestParams,
    ResourceLink, SetLevelRequestParams, TextContent, Tool, ToolAnnotations,
)
from pydantic import ValidationError

from core.operations import OPERATION_ID_HEADER, OPERATION_ORDER_HEADER
from model.element import NativePlacementArgs
from model.project import ProjectEditArgs
from model.tool import BatchTaskStatusArgs
from tools.analyze_media import NAME as _ANALYZE_MEDIA
from tools.capture_frame import NAME as _CAPTURE_FRAME
from tools.download_media import NAME as _DOWNLOAD_MEDIA
from tools.get_queue_status import NAME as _QUEUE_STATUS
from tools.runtime.dispatch import TOOLS, batch_needs_initial_version, tool_uses_premiere

_BATCH = "premiere_batch_adjust"
_BATCH_STATUS = "premiere_get_batch_status"
_PROJECT_OPEN_TOOLS = {"premiere_open_project", "premiere_switch_project"}
_APP_LIFECYCLE_TOOLS = {"premiere_start_app", "premiere_quit_app", "premiere_restart_app"}
_LOG_LEVELS = ("debug", "info", "notice", "warning", "error", "critical", "alert", "emergency")
_TERMINAL = {"completed", "failed"}
_OPERATION_TIMEOUT = httpx.Timeout(None, connect=3, write=30, pool=5)
_logger = logging.getLogger(__name__)


def _result(
    payload: dict[str, Any], *, failed: bool = False, media: Sequence[ImageContent | ResourceLink] = (),
) -> CallToolResult:
    """同时提供机器可读的数据和模型可读的工具结果。"""
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False)), *media],
        structured_content=payload,
        is_error=failed,
    )


def _media_content(payload: dict[str, Any]) -> ImageContent | ResourceLink | None:
    data = payload.pop("image_base64", None)
    mime_type = payload.get("mime_type")
    if isinstance(data, str) and data and mime_type in ("image/png", "image/jpeg"):
        return ImageContent(type="image", mime_type=mime_type, data=data)
    preview = payload.get("preview")
    if payload.get("kind") == "video" and isinstance(preview, dict) and isinstance(preview.get("uri"), str):
        return ResourceLink(type="resource_link", name="preview.mp4", uri=preview["uri"], mime_type="video/mp4")
    return None


def _changed_fields(revisions: list[dict[str, Any]]) -> dict[str, Any]:
    return {"kind": "changes", "changes": [
        {"path": change["path"], "after": change["after"]}
        for revision in revisions for change in revision["changes"]
    ]}


def create_server(backend: httpx.AsyncClient, *, start_premiere: bool = False) -> Server:
    """注册工具目录，并将调用交给现有的 FastAPI。"""
    watchers: set[asyncio.Task[None]] = set()
    startup: asyncio.Task[None] | None = None

    async def start_app() -> None:
        try:
            response = await backend.post("api/tools/premiere_start_app/invoke", json={}, timeout=_OPERATION_TIMEOUT)
            response.raise_for_status()
            state = response.json()
        except (httpx.HTTPError, ValueError) as error:
            _logger.warning("MCP 自动启动 Premiere 失败：%s", error)
            return
        if not isinstance(state, dict) or state.get("bridge_ready") is not True:
            _logger.warning("MCP 启动 Premiere 后，Pymiere Link 尚未就绪。")

    @asynccontextmanager
    async def lifespan(_: Server):
        nonlocal startup
        if start_premiere:
            startup = asyncio.create_task(start_app(), name="premiere-startup")
        try:
            yield
        finally:
            running = (*watchers, startup) if startup is not None else tuple(watchers)
            for watcher in running:
                watcher.cancel()
            await asyncio.gather(*running, return_exceptions=True)

    versions: dict[str, int] = {}
    active_sequences: dict[str, str | None] = {}
    context_project_id: str | None = None
    context_order = 0
    pending_batches: dict[str, tuple[str | None, bool]] = {}
    log_level: LoggingLevel = "info"

    async def set_logging_level(_: ServerRequestContext, params: SetLevelRequestParams) -> EmptyResult:
        nonlocal log_level
        log_level = params.level
        return EmptyResult()

    async def list_tools(_: ServerRequestContext, _params: PaginatedRequestParams | None) -> ListToolsResult:
        tools = [
            Tool(name=name, description=("提交后台批量任务，返回任务 ID。" if name == _BATCH else "") + tool.DESCRIPTION,
                 input_schema=tool.INPUT_MODEL.model_json_schema(),
                 annotations=ToolAnnotations(read_only_hint=True)
                 if name in {"premiere_read_project", "premiere_read_effect_parameters", _CAPTURE_FRAME, _QUEUE_STATUS} else None)
            for name, tool in TOOLS.items()
        ]
        tools.append(Tool(name=_BATCH_STATUS, description="查询批量任务进度。任务结束时返回步骤结果和工程上下文。",
                          input_schema=BatchTaskStatusArgs.model_json_schema(),
                          annotations=ToolAnnotations(read_only_hint=True)))
        return ListToolsResult(tools=tools)

    async def call_tool(ctx: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
        name, arguments = params.name, params.arguments or {}
        if name not in TOOLS and name != _BATCH_STATUS:
            return _result({"code": "tool_not_found", "message": "未注册的 Premiere 工具。"}, failed=True)
        if name == _BATCH_STATUS:
            return await batch_status(arguments)
        return await execute_tool(name, arguments, ctx)

    def accept_context_order(raw_order: str | None) -> bool:
        nonlocal context_order
        try:
            order = int(raw_order) if raw_order is not None else 0
        except (TypeError, ValueError):
            return False
        if not order or order < context_order:
            return False
        context_order = order
        return True

    async def report_progress(ctx: ServerRequestContext, step: int, message: str) -> None:
        with suppress(BrokenResourceError, ClosedResourceError):
            await ctx.session.report_progress(step, message=message)

    async def watch_operation(ctx: ServerRequestContext, operation_id: str) -> None:
        queued_reported = False
        while True:
            try:
                response = await backend.get("api/premiere-queue", timeout=3)
                response.raise_for_status()
                queue = response.json()
                for lane in (queue["premiere"], queue["local"]):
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

    async def execute_tool(name: str, arguments: dict[str, Any], ctx: ServerRequestContext) -> CallToolResult:
        nonlocal context_project_id
        headers = {}
        project_id = arguments.get("project_id")
        first_edit = False
        model = TOOLS[name].INPUT_MODEL
        try:
            if issubclass(model, ProjectEditArgs) or (name == _BATCH and batch_needs_initial_version(arguments)):
                if project_id is None:
                    workspace_response = await backend.get("api/workspace")
                    if not workspace_response.is_success:
                        return _result({"code": "workspace_unavailable", "message": "无法读取当前工作间。"}, failed=True)
                    workspace = workspace_response.json()
                    project_id = workspace.get("project_id") if isinstance(workspace, dict) else None
                    if not isinstance(project_id, str):
                        return _result({"code": "workspace_project_required", "http_status": 409,
                                        "message": "请先为工作间选择一个 Premiere 工程。"}, failed=True)
                if isinstance(project_id, str):
                    if project_id == context_project_id and project_id in versions:
                        arguments = {**arguments, "project_id": project_id, "expected_version": versions[project_id]}
                        headers["X-Include-Project-Changes"] = "1"
                        sequence = active_sequences.get(project_id)
                        sequence_field = model.model_fields.get("sequence_id")
                        if sequence and sequence_field and not sequence_field.is_required() and arguments.get("sequence_id") is None:
                            arguments["sequence_id"] = sequence
                    else:
                        calls = arguments.get("calls", []) if name == _BATCH else []
                        native = issubclass(model, NativePlacementArgs) or any(
                            isinstance(call, dict) and isinstance(call.get("name"), str)
                            and call["name"] in TOOLS and issubclass(TOOLS[call["name"]].INPUT_MODEL, NativePlacementArgs)
                            for call in (calls if isinstance(calls, list) else [])
                        )
                        if native:
                            order_before_read = context_order
                            response = await backend.get(f"api/projects/{quote(project_id, safe='')}")
                            data = response.json()
                            if not response.is_success:
                                return tool_response(name, arguments, project_id, False, response.status_code, data)
                            project = data.get("project") if isinstance(data, dict) else None
                            version = project.get("edit_version") if isinstance(project, dict) else None
                            if not isinstance(version, int) or project.get("project_id") != project_id:
                                return _result({"code": "invalid_backend_response", "message": "后端未确认磁盘工程版本。"}, failed=True)
                            if context_order == order_before_read:
                                context_project_id, versions[project_id] = project_id, version
                                active_sequences.pop(project_id, None)
                            return _result({"code": "project_context_required", "project_id": project_id,
                                            "message": "已读取工程目录，请用保存的序列信息规划原生放置。",
                                            "context": {"kind": "snapshot", "project": data}}, failed=True)
                        first_edit = True
                        name = "premiere_read_project"
                        arguments = {"project_id": project_id, "full_context": True}
            if name == _BATCH:
                headers["X-Include-Project-Changes"] = "1"
                response = await backend.post("api/batch-tasks", json=arguments, headers=headers)
            else:
                operation_id = str(uuid4())
                headers[OPERATION_ID_HEADER] = operation_id
                progress = None
                metadata = ctx.params.get("_meta") if ctx.params else None
                if name != _QUEUE_STATUS and isinstance(metadata, dict) and metadata.get("progressToken") is not None:
                    progress = asyncio.create_task(watch_operation(ctx, operation_id))
                try:
                    response = await backend.post(f"api/tools/{name}/invoke", json=arguments, headers=headers,
                                                  timeout=4 if name == _QUEUE_STATUS else _OPERATION_TIMEOUT)
                finally:
                    if progress is not None:
                        progress.cancel()
                        with suppress(asyncio.CancelledError):
                            await progress
        except httpx.TimeoutException:
            return _result({"code": "backend_timeout", "message": "后端调用超时。编辑请求请先重新读取工程确认结果。"},
                           failed=True)
        except httpx.RequestError:
            return _result({"code": "backend_unavailable", "message": "无法完成 FastAPI 请求，请检查服务地址和运行状态。"},
                           failed=True)
        except ValueError:
            return _result({"code": "invalid_backend_response", "message": "FastAPI 返回了无法识别的工作间。"}, failed=True)

        try:
            body = response.json()
        except ValueError:
            body = None
        if name == _BATCH and response.is_success:
            if not isinstance(body, dict) or not isinstance(body.get("task_id"), str):
                return _result({"code": "invalid_backend_response", "message": "后端未返回批量任务 ID。"}, failed=True)
            task_id = body["task_id"]
            pending_batches[task_id] = (project_id if isinstance(project_id, str) else None,
                                        tool_uses_premiere(name, arguments))
            # 新版协议的日志绑定到尚未结束的请求，后台任务的完成状态可直接查询。
            if ctx.protocol_version < "2026-07-28":
                watcher = asyncio.create_task(watch_batch(task_id, ctx.session))
                watchers.add(watcher)
                watcher.add_done_callback(watchers.discard)
            body.pop("queue_order", None)
            await report_progress(ctx, 1, "批量任务已提交，可查询队列和批量进度。")
            return _result({**body, "status_tool": _BATCH_STATUS, "queue_tool": _QUEUE_STATUS})
        update_context = tool_uses_premiere(name, arguments) and accept_context_order(response.headers.get(OPERATION_ORDER_HEADER))
        result = tool_response(name, arguments, project_id, first_edit, response.status_code, body, update_context=update_context)
        if name != _QUEUE_STATUS:
            await report_progress(ctx, 3, "任务已返回错误或更新的工程上下文。" if result.is_error else "任务已完成。")
        return result

    async def watch_batch(task_id: str, session: ServerSession) -> None:
        while True:
            await asyncio.sleep(1)
            try:
                response = await backend.get(f"api/batch-tasks/{task_id}", timeout=4)
                if response.status_code == 404:
                    state = {"task_id": task_id, "status": "unavailable"}
                    break
                if response.is_success:
                    task = response.json()
                    if isinstance(task, dict) and task.get("status") in _TERMINAL:
                        state = {key: task[key] for key in ("task_id", "status", "processed_steps", "total_steps")}
                        break
            except (httpx.RequestError, ValueError):
                continue
        level: LoggingLevel = "notice" if state["status"] == "completed" else "warning"
        if _LOG_LEVELS.index(level) >= _LOG_LEVELS.index(log_level):
            with suppress(BrokenResourceError, ClosedResourceError):
                await session.send_log_message(level, {**state, "event": "premiere_batch_finished",
                                                       "status_tool": _BATCH_STATUS},
                                               logger="simple-video-edit.batch")

    async def batch_status(arguments: dict[str, Any]) -> CallToolResult:
        try:
            task_id = str(BatchTaskStatusArgs.model_validate(arguments).task_id)
        except ValidationError:
            return _result({"code": "validation_error", "message": "请提供有效的批量任务 ID。"}, failed=True)
        try:
            response = await backend.get(f"api/batch-tasks/{task_id}", timeout=4)
            body = response.json()
        except (httpx.RequestError, ValueError):
            return _result({"code": "batch_status_unavailable", "message": "暂时无法读取批量任务进度。"}, failed=True)
        if not response.is_success:
            if response.status_code == 404 and pending_batches.pop(task_id, (None, False))[1]:
                forget_premiere_context()
            return tool_response(_BATCH, {}, None, False, response.status_code, body, update_context=False)
        if not isinstance(body, dict) or body.get("status") not in _TERMINAL | {"queued", "running"}:
            return _result({"code": "invalid_backend_response", "message": "后端返回了无法识别的批量任务状态。"}, failed=True)
        if body["status"] not in _TERMINAL:
            body.pop("queue_order", None)
            return _result(body)
        summary = {key: value for key, value in body.items() if key not in {"error", "result", "queue_order"}}
        error = body.get("error")
        project_id, uses_premiere = pending_batches.pop(task_id, (None, False))
        update_context = uses_premiere and accept_context_order(body.get("queue_order"))
        outcome = tool_response(_BATCH, {}, project_id, False,
                                error["http_status"] if error else 200,
                                {"detail": error["detail"]} if error else body["result"], update_context=update_context)
        return _result(
            {**summary, "result": outcome.structured_content}, failed=body["status"] == "failed",
            media=[item for item in outcome.content if isinstance(item, (ImageContent, ResourceLink))],
        )

    def forget_premiere_context(project_id: str | None = None) -> None:
        nonlocal context_project_id
        if project_id is None:
            context_project_id = None
            versions.clear()
            active_sequences.clear()
        else:
            if context_project_id == project_id:
                context_project_id = None
            versions.pop(project_id, None)
            active_sequences.pop(project_id, None)

    def tool_response(
        name: str, arguments: dict[str, Any], project_id: Any, first_edit: bool, status: int, body: Any, *,
        update_context: bool = True,
    ) -> CallToolResult:
        nonlocal context_project_id
        if not 200 <= status < 300:
            detail = body.get("detail") if isinstance(body, dict) else None
            if isinstance(detail, dict):
                payload = {**detail, "http_status": status}
                if update_context and payload.get("exited") is True:
                    forget_premiere_context()
                if payload.get("code") == "version_conflict":
                    return version_conflict(project_id or detail.get("project_id"), detail, update_context)
                if update_context and payload.get("code") in {"sequence_mismatch", "workspace_project_mismatch"} and isinstance(project_id, str):
                    versions.pop(project_id, None)
                    active_sequences.pop(project_id, None)
            else:
                payload = {"http_status": status, "detail": detail or "FastAPI 返回错误。"}
            return _result(payload, failed=True)
        if not isinstance(body, dict):
            return _result({"code": "invalid_backend_response", "message": "FastAPI 返回了无法识别的工具结果。"},
                           failed=True)
        if name in {_CAPTURE_FRAME, _ANALYZE_MEDIA}:
            preview = _media_content(body)
            if preview is None and (name == _CAPTURE_FRAME or body.get("kind") in {"image", "video"}):
                return _result({"code": "invalid_backend_response", "message": "FastAPI 未返回素材预览。"}, failed=True)
            return _result(body, media=[preview] if preview is not None else [])
        if name == _DOWNLOAD_MEDIA:
            return _result(body, failed=body.get("downloaded") is False)

        project_id = body.get("project_id")
        version = body.pop("edit_version", None)
        revisions = body.pop("project_changes", None)
        if name == "premiere_read_project" or name in _PROJECT_OPEN_TOOLS:
            if not isinstance(project_id, str) or not isinstance(version, int):
                return _result({"code": "invalid_backend_response", "message": "后端未确认工程版本。"}, failed=True)
            sequence = body.get("active_sequence_id")
            unchanged = (context_project_id == project_id and versions.get(project_id) == version
                         and active_sequences.get(project_id) == sequence)
            if update_context:
                context_project_id = project_id
                versions[project_id], active_sequences[project_id] = version, sequence
            workspace = body.pop("workspace", None)
            use_snapshot = name in _PROJECT_OPEN_TOOLS or arguments.get("full_context") or not unchanged
            context = {
                "kind": "snapshot", "project": body,
            } if use_snapshot else {"kind": "unchanged"}
            payload = {"project_id": project_id, "active_sequence_id": sequence, "context": context}
            if name == "premiere_open_project":
                payload["opened"] = True
            if workspace is not None:
                payload["workspace"] = workspace
            if first_edit:
                payload.update(code="project_context_required", message="已读取工程，请根据工程快照规划编辑。")
            return _result(payload, failed=first_edit)

        if isinstance(project_id, str) and isinstance(version, int) and revisions is not None:
            body["context"] = _changed_fields(revisions)
            if update_context:
                versions[project_id] = version
                if name == "premiere_create_sequence" and body.get("sequence_id"):
                    active_sequences[project_id] = body["sequence_id"]
                elif name == _BATCH and body.get("active_sequence_id"):
                    active_sequences[project_id] = body["active_sequence_id"]
        sequence = body.get("active_sequence_id")
        if update_context and name == "premiere_switch_sequence" and isinstance(project_id, str) and isinstance(sequence, str):
            active_sequences[project_id] = sequence
        if update_context and name in _APP_LIFECYCLE_TOOLS and (name != "premiere_start_app" or not body.get("already_running")):
            forget_premiere_context()
        if update_context and name == "premiere_close_project" and isinstance(project_id, str):
            forget_premiere_context(project_id)
        media: list[ImageContent | ResourceLink] = []
        if name == _BATCH:
            for step in body.get("results", []):
                result = step.get("result")
                if (update_context and step.get("name") == "premiere_switch_sequence" and step.get("status") == "succeeded"
                        and isinstance(project_id, str) and isinstance(sequence, str)):
                    active_sequences[project_id] = sequence
                if isinstance(result, dict):
                    result.pop("edit_version", None)
                    step_name = step.get("name")
                    if step_name in {_CAPTURE_FRAME, _ANALYZE_MEDIA} and (preview := _media_content(result)) is not None:
                        media.append(preview)
                    if update_context and step_name in _APP_LIFECYCLE_TOOLS and (step_name != "premiere_start_app" or not result.get("already_running")):
                        forget_premiere_context()
                    if update_context and step_name == "premiere_close_project" and isinstance(result.get("project_id"), str):
                        forget_premiere_context(result["project_id"])
                error = step.get("error")
                if isinstance(error, dict) and error.get("code") == "version_conflict":
                    for key in ("expected_version", "current_version", "changes"):
                        error.pop(key, None)
                if update_context and isinstance(error, dict) and error.get("code") == "sequence_mismatch" and isinstance(project_id, str):
                    versions.pop(project_id, None)
                    active_sequences.pop(project_id, None)
        if update_context and body.get("workspace_switched"):
            context_project_id = None
        failed = body.get("saved") is False or any(
            body.get(key) for key in ("mutation_error", "organization_errors", "catalog_error", "workspace_error", "restore_error")
        )
        return _result(body, failed=failed, media=media)

    def version_conflict(project_id: str | None, detail: dict[str, Any], update_context: bool) -> CallToolResult:
        version = detail.get("current_version")
        if update_context and isinstance(project_id, str):
            if isinstance(version, int):
                versions[project_id] = version
            else:
                versions.pop(project_id, None)
                active_sequences.pop(project_id, None)
        return _result({"code": "project_context_changed", "http_status": 409, "project_id": project_id,
                        "message": "工程已变化，请根据新信息重新规划。",
                        "context": _changed_fields(detail.get("changes", []))}, failed=True)

    return Server(
        "simple-video-edit",
        instructions=(
            "强制制作规则：所有用于成片的剪辑、画面合成、转场、字幕、特效、关键帧动画和最终渲染都必须在 Premiere Pro 内完成。"
            "禁止用 FFmpeg、外部脚本或任何第三方工具预先合成画面或渲染阶段视频，再把结果导入 PR。"
            "所有可拆分的元素都必须逐件导入或在 PR 内原生创建，按独立轨道或图层编辑，用 premiere_add_keyframes 设置动画。"
            "纯色块、矩形、圆形、边框等尽可能拆成独立的静态透明 PNG 部件，每个文件只含一个部件，再到 PR 里组装和做动画。"
            "FFmpeg 生成的视频分析副本和图片拼图仅供模型查看。导入 PR 时使用原始素材路径，禁止把分析副本当成时间轴素材。"
            "Premiere 工具默认使用当前工作间的工程。调用 premiere_switch_project 切换工程，"
            "可用 premiere_open_project 打开工程，premiere_close_project 保存并关闭工程。"
            "调用 premiere_place_text 或 premiere_place_subtitle 前，用 premiere_close_project 保存并关闭目标工程。"
            "Premiere Pro 应用及其他工程可以保持打开。"
            "调用 premiere_read_project 了解当前工程和活动序列，调用 premiere_switch_sequence 切换活动序列。"
            "用 premiere_capture_frame 检查画面布局、遮挡和文字效果，传 times_seconds 把多个时间点拼成一张带标签的图。"
            "创作视频时先读取完整工程上下文，查看 script_assets。每当找到要使用的素材，先调用 premiere_register_element 登记，"
            "填写实际发现位置 source 和自然语言分析 analyze，再通过返回的 element_id 引用素材。"
            "用 premiere_download_media 获取原始素材。用 premiere_analyze_media 生成仅供查看的预览和音频测量，"
            "再把预览交给支持视频的多模态理解工具。"
            "写好按章节和条目组织的脚本并调用 premiere_create_script 登记，成功后再根据条目的始末时间、素材和制作说明剪辑。"
            "修改计划时先调用 premiere_edit_script_item，再采用返回的条目时间。继续已有视频时，用 full_context 读取工程关联的 script。"
            "如果编辑请求收到新的工程上下文，该编辑尚未执行，请先按返回的变化更新计划。"
            "Premiere 操作按后端收到的顺序执行。可随时用 premiere_get_queue_status 查询待办和正在执行的任务。"
            "批量调用返回任务 ID。用 premiere_get_batch_status 查询处理进度、最终结果和工程上下文。"
        ),
        lifespan=lifespan,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        on_set_logging_level=set_logging_level,
    )


async def serve(base_url: str, *, start_premiere: bool = False) -> None:
    """通过 stdio 提供工具，复用指定地址的 FastAPI。"""
    async with httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(90, connect=3),
                                 trust_env=False) as backend:
        server = create_server(backend, start_premiere=start_premiere)
        async with stdio_server() as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options())


def main() -> None:
    """MCP 主入口。读取后端地址及 Premiere 启动选项。"""
    parser = argparse.ArgumentParser(description="SimpleVideoEdit MCP 服务")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="现有 FastAPI 的地址。")
    parser.add_argument("--start-premiere", action="store_true", help="MCP 启动时让后端启动 Premiere Pro。")
    options = parser.parse_args()
    asyncio.run(serve(options.base_url, start_premiere=options.start_premiere))


if __name__ == "__main__":
    main()
