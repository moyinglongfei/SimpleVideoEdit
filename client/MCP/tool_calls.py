import asyncio
import json
from collections.abc import Sequence
from contextlib import suppress
from ntpath import normcase as windows_path_key
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx
from mcp.server import ServerRequestContext
from mcp.types import (
    CallToolRequestParams, CallToolResult, ImageContent, ListToolsResult, PaginatedRequestParams,
    ResourceLink, TextContent, Tool, ToolAnnotations,
)
from pydantic import ValidationError

from core.operations import OPERATION_ID_HEADER, OPERATION_ORDER_HEADER
from model.pr_element import NativePlacementArgs
from model.pr_project import ProjectEditArgs
from model.tool import BatchTaskStatusArgs
from tools.ae.capture_frame import NAME as _AE_CAPTURE_FRAME
from tools.common.analyze_media import NAME as _ANALYZE_MEDIA
from tools.pr.capture_frame import NAME as _CAPTURE_FRAME
from tools.common.download_media import NAME as _DOWNLOAD_MEDIA
from tools.common import list_operations, read_prompt, read_script_context, read_workspace
from tools.common.get_queue_status import NAME as _QUEUE_STATUS
from tools.runtime.dispatch import (
    AE_PROJECT_EDITS, AE_TOOLS, TOOLS, batch_needs_initial_version, batch_uses_ae, tool_uses_premiere, tools_for_host,
)

from .notifications import BATCH_STATUS_TOOL, TERMINAL_BATCH_STATES, Notifications, report_progress
from .script_context import SCRIPT_UPDATE, ScriptContext, script_plan_changed
from .tool_notifications import ToolNotifications

_BATCH = "batch_adjust"
_FRAME_TOOLS = {_CAPTURE_FRAME, _AE_CAPTURE_FRAME}
_PROJECT_OPEN_TOOLS = {"pr_open_project", "switch_project"}
_APP_LIFECYCLE_TOOLS = {"pr_start_app", "pr_quit_app", "restart_app"}
OPERATION_TIMEOUT = httpx.Timeout(None, connect=3, write=30, pool=5)
_SCRIPT_WRITES = {"create_script", "edit_script_item"}
_LAYOUT_WRITE = "edit_script_item_layout"
SCRIPT_TOOL = read_script_context.NAME


def _compact_schema(schema: Any) -> Any:
    """移除 JSON Schema 中对模型无信息量的自动生成 title 与冗余 default=null。"""
    if isinstance(schema, list):
        return [_compact_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    compacted: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "title" and isinstance(value, str):
            continue
        if key == "default" and value is None:
            continue
        if key in {"properties", "$defs"} and isinstance(value, dict):
            compacted[key] = {name: _compact_schema(sub) for name, sub in value.items()}
        else:
            compacted[key] = _compact_schema(value)
    return compacted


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


def create_tool_handlers(
    backend: httpx.AsyncClient,
    scripts: ScriptContext,
    notifications: Notifications,
    tool_notifications: ToolNotifications,
    *,
    pr_instructions: str = "",
    ae_instructions: str = "",
    host: str = "all",
):
    exposed_tools = tools_for_host(host)
    ae_versions: dict[str, tuple[int, str]] = {}
    ae_context_id: str | None = None
    ae_context_order = -1
    host_instructions = {
        "pr": pr_instructions if host in ("all", "pr") else "",
        "ae": ae_instructions if host in ("all", "ae") else "",
    }
    sent_host_instructions: set[str] = set()

    def attach_host_instructions(host: str, payload: dict[str, Any]) -> None:
        text = host_instructions.get(host, "")
        if text and host not in sent_host_instructions:
            payload["instructions"] = text
            sent_host_instructions.add(host)

    def ae_response(name: str, arguments: dict, response: httpx.Response, body: Any) -> CallToolResult:
        nonlocal ae_context_id, ae_context_order
        order = response.headers.get(OPERATION_ORDER_HEADER, "")
        update = order.isdecimal() and int(order) >= ae_context_order
        if update:
            ae_context_order = int(order)
        if not isinstance(body, dict):
            return _result({"code": "invalid_backend_response", "message": "FastAPI 返回了无法识别的 AE 结果。"}, failed=True)
        if not response.is_success:
            detail = body.get("detail")
            if not isinstance(detail, dict):
                return _result({"http_status": response.status_code, "detail": detail}, failed=True)
            payload = {**detail, "http_status": response.status_code}
            version = payload.pop("current_version", None)
            payload.pop("expected_version", None)
            project_id, path = payload.get("project_id"), payload.get("project_path")
            if payload.get("code") in {"project_context_required", "version_conflict"}:
                if update and isinstance(project_id, str) and isinstance(path, str) and isinstance(version, int):
                    ae_context_id = project_id
                    ae_versions[project_id] = (version, path)
                if payload.get("code") == "version_conflict":
                    payload["code"] = "project_context_changed"
                    payload["context"] = _changed_fields(payload.pop("changes", []))
                else:
                    payload["context"]["project"].pop("edit_version", None)
                    attach_host_instructions("ae", payload)
            elif update and payload.get("code") in {"ae_project_mismatch", "workspace_project_mismatch"}:
                ae_context_id = None
            return _result(payload, failed=True)

        version = body.pop("edit_version", None)
        revisions = body.pop("project_changes", None)
        project_id, path = body.get("project_id"), body.get("project_path")
        if revisions is not None:
            body["context"] = _changed_fields(revisions)
        if update:
            if name == "ae_quit_app" or (name == "ae_start_app" and not body.get("already_running")):
                ae_context_id = None
                ae_versions.clear()
            elif name in {"ae_close_project", "delete_project"}:
                if ae_context_id == project_id or name == "ae_close_project":
                    ae_context_id = None
                ae_versions.pop(project_id, None)
            elif name == "ae_read_project" and arguments.get("project_id") is None and project_id is None:
                ae_context_id = None
            elif (name in AE_PROJECT_EDITS or name in {_BATCH, "ae_read_project", "ae_open_project", "ae_create_project"}) and (
                isinstance(project_id, str) and isinstance(path, str) and isinstance(version, int)
            ):
                ae_versions[project_id] = (version, path)
                ae_context_id = project_id
        if name in {"ae_read_project", "ae_open_project", "ae_create_project"}:
            attach_host_instructions("ae", body)
        return _result(body)

    versions: dict[str, int] = {}
    active_sequences: dict[str, str | None] = {}
    context_project_id: str | None = None
    context_order = 0
    pending_batches: dict[str, tuple[str | None, bool, bool]] = {}

    async def list_tools(_: ServerRequestContext, _params: PaginatedRequestParams | None) -> ListToolsResult:
        prompt_description = read_prompt.DESCRIPTION
        try:
            response = await backend.post(f"api/tools/{read_prompt.NAME}/invoke", json={}, timeout=5)
            response.raise_for_status()
            prompt_description = read_prompt.describe(response.json())
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
        tools = [
            Tool(name=name, description=prompt_description if name == read_prompt.NAME else
                 ("提交后台批量任务，返回任务 ID。" if name == _BATCH else "") + tool.DESCRIPTION,
                 input_schema=_compact_schema(tool.INPUT_MODEL.model_json_schema()),
                 annotations=ToolAnnotations(read_only_hint=True)
                 if name in {"pr_read_project", "pr_read_effect_parameters", "ae_read_project", "list_projects", "read_layer",
                             "ae_read_effects", "ae_read_effect_parameters", "read_keyframe_properties", "list_eases", "read_animation_presets",
                             "read_script_item_layout", "read_preference", "track_video", read_workspace.NAME, list_operations.NAME, *_FRAME_TOOLS, _QUEUE_STATUS} else None)
            for name, tool in exposed_tools.items()
        ]
        tools.append(Tool(name=BATCH_STATUS_TOOL, description="查询批量任务进度。任务结束时返回步骤结果和工程上下文。",
                          input_schema=_compact_schema(BatchTaskStatusArgs.model_json_schema()),
                          annotations=ToolAnnotations(read_only_hint=True)))
        tools.append(Tool(name=SCRIPT_TOOL, description=read_script_context.DESCRIPTION,
                          input_schema=_compact_schema(read_script_context.INPUT_MODEL.model_json_schema()),
                          annotations=ToolAnnotations(read_only_hint=True)))
        return ListToolsResult(tools=tools)

    async def call_tool(ctx: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
        name, arguments = params.name, params.arguments or {}
        if name not in exposed_tools and name not in {BATCH_STATUS_TOOL, SCRIPT_TOOL}:
            return _result({"code": "tool_not_found", "message": "未注册或当前宿主范围未启用的工具。"}, failed=True)
        snapshots, updates = await tool_notifications.before_tool(full=SCRIPT_UPDATE if name == SCRIPT_TOOL else None)
        baseline = snapshots.get(SCRIPT_UPDATE)
        update = updates.get(SCRIPT_UPDATE)
        if name == SCRIPT_TOOL:
            if SCRIPT_UPDATE not in snapshots:
                return _result({**updates, "code": "script_context_unavailable", "message": "暂时无法读取工作间脚本。"}, failed=True)
            return _result(updates)
        if update is not None and script_plan_changed(update) and (
            name in AE_PROJECT_EDITS | _SCRIPT_WRITES | {"export_sequence", "ae_export_composition", _LAYOUT_WRITE}
            or name == _BATCH and (batch_uses_ae(arguments) or batch_needs_initial_version(arguments))
            or name in TOOLS and issubclass(TOOLS[name].INPUT_MODEL, ProjectEditArgs)
        ):
            return _result({**updates, "code": "script_context_changed",
                            "message": "编辑尚未执行。请按最新脚本调整计划后重新提交。"}, failed=True)
        result = await batch_status(arguments) if name == BATCH_STATUS_TOOL else await execute_tool(name, arguments, ctx)
        payload = result.structured_content
        if isinstance(payload, dict):
            if name == read_prompt.NAME and not result.is_error and arguments.get("activate"):
                for target_host, key in (("pr", "pr_instructions"), ("ae", "ae_instructions")):
                    value = payload.get(key)
                    if isinstance(value, str):
                        host_instructions[target_host] = value if host in ("all", target_host) else ""
                        sent_host_instructions.discard(target_host)
            if name in _SCRIPT_WRITES and not result.is_error:
                scripts.remember_write(baseline, payload, created=name == "create_script")
            if name == _LAYOUT_WRITE and not result.is_error:
                scripts.remember_layout(baseline, payload)
            if updates:
                return _result({**payload, **updates}, failed=result.is_error,
                               media=[item for item in result.content if isinstance(item, (ImageContent, ResourceLink))])
        return result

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

    async def execute_tool(name: str, arguments: dict[str, Any], ctx: ServerRequestContext) -> CallToolResult:
        nonlocal context_project_id
        headers = {}
        project_id = arguments.get("project_id")
        ae_batch = name == _BATCH and batch_uses_ae(arguments)
        first_edit = False
        model = TOOLS[name].INPUT_MODEL
        try:
            if name in AE_PROJECT_EDITS or ae_batch:
                path = arguments.get("project_path")
                ae_id = project_id if isinstance(project_id, str) else None
                if isinstance(path, str):
                    ae_id = next((key for key, (_, cached_path) in ae_versions.items()
                                  if windows_path_key(cached_path) == windows_path_key(path)), None)
                elif ae_id is None:
                    workspace_response = await backend.get("api/workspace")
                    if not workspace_response.is_success:
                        return _result({"code": "workspace_unavailable", "message": "无法读取当前工作间。"}, failed=True)
                    workspace = workspace_response.json()
                    ae_id = workspace.get("ae_project_id") if isinstance(workspace, dict) else None
                    if isinstance(ae_id, str):
                        arguments = {**arguments, "project_id": ae_id}
                if ae_id is not None and ae_id == ae_context_id and ae_id in ae_versions:
                    arguments = {**arguments, "expected_version": ae_versions[ae_id][0]}
                if ae_batch:
                    project_id = ae_id
                headers["X-Include-Project-Changes"] = "1"
            if issubclass(model, ProjectEditArgs) or (name == _BATCH and not ae_batch and batch_needs_initial_version(arguments)):
                if project_id is None:
                    workspace_response = await backend.get("api/workspace")
                    if not workspace_response.is_success:
                        return _result({"code": "workspace_unavailable", "message": "无法读取当前工作间。"}, failed=True)
                    workspace = workspace_response.json()
                    project_id = workspace.get("pr_project_id") if isinstance(workspace, dict) else None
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
                            payload = {"code": "project_context_required", "project_id": project_id,
                                       "message": "已读取工程目录，请用保存的序列信息规划原生放置。",
                                       "context": {"kind": "snapshot", "project": data}}
                            attach_host_instructions("pr", payload)
                            return _result(payload, failed=True)
                        first_edit = True
                        name = "pr_read_project"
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
                    progress = asyncio.create_task(notifications.watch_operation(ctx, operation_id))
                try:
                    response = await backend.post(f"api/tools/{name}/invoke", json=arguments, headers=headers,
                                                  timeout=4 if name == _QUEUE_STATUS else OPERATION_TIMEOUT)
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
                                        tool_uses_premiere(name, arguments), ae_batch)
            notifications.track_batch(ctx, task_id, ae=ae_batch)
            body.pop("queue_order", None)
            await report_progress(ctx, 1, "批量任务已提交，可查询队列和批量进度。")
            return _result({**body, "status_tool": BATCH_STATUS_TOOL, "queue_tool": _QUEUE_STATUS})
        if name in AE_TOOLS and name not in _FRAME_TOOLS:
            result = ae_response(name, arguments, response, body)
        else:
            update_context = tool_uses_premiere(name, arguments) and accept_context_order(response.headers.get(OPERATION_ORDER_HEADER))
            result = tool_response(name, arguments, project_id, first_edit, response.status_code, body, update_context=update_context)
        if name != _QUEUE_STATUS:
            await report_progress(ctx, 3, "任务已返回错误或更新的工程上下文。" if result.is_error else "任务已完成。")
        return result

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
            if response.status_code == 404 and pending_batches.pop(task_id, (None, False, False))[1]:
                forget_premiere_context()
            return tool_response(_BATCH, {}, None, False, response.status_code, body, update_context=False)
        if not isinstance(body, dict) or body.get("status") not in TERMINAL_BATCH_STATES | {"queued", "running"}:
            return _result({"code": "invalid_backend_response", "message": "后端返回了无法识别的批量任务状态。"}, failed=True)
        if body["status"] not in TERMINAL_BATCH_STATES:
            body.pop("queue_order", None)
            return _result(body)
        summary = {key: value for key, value in body.items() if key not in {"error", "result", "queue_order"}}
        error = body.get("error")
        project_id, uses_premiere, uses_ae = pending_batches.pop(task_id, (None, False, False))
        status_code = error["http_status"] if error else 200
        payload = {"detail": error["detail"]} if error else body["result"]
        target = payload.get("detail", payload)
        if uses_ae or (isinstance(target, dict) and str(target.get("project_path", "")).lower().endswith(".aep")):
            outcome = ae_response(_BATCH, {}, httpx.Response(status_code, headers={
                OPERATION_ORDER_HEADER: str(body.get("queue_order", "")),
            }), payload)
        else:
            update_context = uses_premiere and accept_context_order(body.get("queue_order"))
            outcome = tool_response(_BATCH, {}, project_id, False, status_code, payload, update_context=update_context)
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
        if name in _FRAME_TOOLS or name == _ANALYZE_MEDIA:
            preview = _media_content(body)
            if preview is None and (name in _FRAME_TOOLS or body.get("kind") in {"image", "video"}):
                return _result({"code": "invalid_backend_response", "message": "FastAPI 未返回素材预览。"}, failed=True)
            return _result(body, media=[preview] if preview is not None else [])
        if name == _DOWNLOAD_MEDIA:
            return _result(body, failed=body.get("downloaded") is False)
        project_id = body.get("project_id")
        version = body.pop("edit_version", None)
        revisions = body.pop("project_changes", None)
        if name == "pr_read_project" or name in _PROJECT_OPEN_TOOLS:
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
            if name == "pr_open_project":
                payload["opened"] = True
            if workspace is not None:
                payload["workspace"] = workspace
            if first_edit:
                payload.update(code="project_context_required", message="已读取工程，请根据工程快照规划编辑。")
            attach_host_instructions("pr", payload)
            return _result(payload, failed=first_edit)

        if isinstance(project_id, str) and isinstance(version, int) and revisions is not None:
            body["context"] = _changed_fields(revisions)
            if update_context:
                versions[project_id] = version
                if name == "create_sequence" and body.get("sequence_id"):
                    active_sequences[project_id] = body["sequence_id"]
                elif name == _BATCH and body.get("active_sequence_id"):
                    active_sequences[project_id] = body["active_sequence_id"]
        sequence = body.get("active_sequence_id")
        if update_context and name == "switch_sequence" and isinstance(project_id, str) and isinstance(sequence, str):
            active_sequences[project_id] = sequence
        if update_context and name in _APP_LIFECYCLE_TOOLS and (name != "pr_start_app" or not body.get("already_running")):
            forget_premiere_context()
        if update_context and name == "pr_close_project" and isinstance(project_id, str):
            forget_premiere_context(project_id)
        media: list[ImageContent | ResourceLink] = []
        if name == _BATCH:
            for step in body.get("results", []):
                result = step.get("result")
                if (update_context and step.get("name") == "switch_sequence" and step.get("status") == "succeeded"
                        and isinstance(project_id, str) and isinstance(sequence, str)):
                    active_sequences[project_id] = sequence
                if isinstance(result, dict):
                    result.pop("edit_version", None)
                    step_name = step.get("name")
                    if step_name in {_CAPTURE_FRAME, _ANALYZE_MEDIA} and (preview := _media_content(result)) is not None:
                        media.append(preview)
                    if update_context and step_name in _APP_LIFECYCLE_TOOLS and (step_name != "pr_start_app" or not result.get("already_running")):
                        forget_premiere_context()
                    if update_context and step_name == "pr_close_project" and isinstance(result.get("project_id"), str):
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

    return list_tools, call_tool
