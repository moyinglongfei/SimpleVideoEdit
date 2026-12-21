from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from core.batch_tasks import create_batch_task, get_batch_task, run_batch_task
from core.operations import OPERATION_ID_HEADER, OPERATION_ORDER_HEADER, OperationHandle, operation_queue
from database.connection import DatabaseError
from database.models import Operation
from database.repositories.operation_log import recent_operations
from exceptions import AfterEffectsError, PremiereError, WorkspaceProjectNotFound
from model.operation import OperationRecord, QueueStatus
from model.pr_project import ProjectEditArgs
from model.tool import BatchTaskArgs, BatchTaskState, BatchToolArgs, LegacyVersion, ToolDescriptor, ToolResult
from tools.common import get_queue_status, list_operations as operations_tool, read_preference, read_prompt, read_workspace
from tools.runtime.dispatch import AE_PROJECT_EDITS, TOOLS, dispatch, tool_lane
from tools.runtime.operation_log import log_tool_arguments, log_tool_result, record_operation


router = APIRouter()


@router.get("/api/operations")
def list_operations(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    before_id: Annotated[int | None, Query(ge=1)] = None,
) -> list[OperationRecord]:
    try:
        return recent_operations(limit, before_id)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取操作记录。") from error


@router.get("/api/tools")
def list_tools() -> list[ToolDescriptor]:
    try:
        prompt_description = read_prompt.describe(read_prompt.execute(read_prompt.INPUT_MODEL()))
    except (OSError, DatabaseError):
        prompt_description = read_prompt.DESCRIPTION
    return [
        {"name": name, "description": prompt_description if name == read_prompt.NAME else tool.DESCRIPTION,
         "input_schema": tool.INPUT_MODEL.model_json_schema()}
        for name, tool in TOOLS.items()
    ]


@router.post("/api/tools/{name}/invoke", response_model=None, responses={
    200: {"model": ToolResult, "description": "工具执行结果，字段由路径中的工具名称决定。"},
})
async def invoke_tool(
    name: str, arguments: dict[str, Any], request: Request, response: Response,
    operation_id: Annotated[UUID | None, Header(alias=OPERATION_ID_HEADER)] = None,
) -> ToolResult:
    if name in {get_queue_status.NAME, operations_tool.NAME, read_workspace.NAME, read_preference.NAME, read_prompt.NAME}:
        tool = TOOLS[name]
        try:
            inputs = tool.INPUT_MODEL.model_validate(arguments)
            if name in {operations_tool.NAME, read_preference.NAME, read_prompt.NAME}:
                return await run_in_threadpool(tool.execute, inputs)
            return tool.execute(inputs)
        except ValidationError as error:
            raise HTTPException(422, error.errors(include_context=False, include_input=False, include_url=False)) from error
        except PremiereError as error:
            raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
        except (OSError, DatabaseError) as error:
            raise HTTPException(503, "暂时无法读取本地数据。") from error
    include_changes = request.headers.get("x-include-project-changes") == "1"
    job = _submit_tool_operation(
        name, arguments, lambda: _run_tool(name, arguments, include_changes=include_changes), operation_id=operation_id,
    )
    headers = {OPERATION_ID_HEADER: str(job.operation_id), OPERATION_ORDER_HEADER: str(job.order)}
    try:
        result = await job.wait()
    except HTTPException as error:
        raise HTTPException(error.status_code, error.detail, {**(error.headers or {}), **headers}) from error
    response.headers.update(headers)
    return result


@router.get("/api/premiere-queue")
async def premiere_queue_status() -> QueueStatus:
    return operation_queue.status()


@router.post("/api/batch-tasks", status_code=202)
async def submit_batch_task(inputs: BatchTaskArgs, request: Request) -> BatchTaskState:
    task_id = uuid4()
    arguments = inputs.model_dump(exclude_none=True)
    include_changes = request.headers.get("x-include-project-changes") == "1"
    job = _submit_tool_operation(
        "batch_adjust", arguments,
        lambda: run_batch_task(task_id, lambda progress: _run_tool(
            "batch_adjust", arguments, include_changes=include_changes, progress=progress,
        )), operation_id=task_id,
    )
    return create_batch_task(task_id, len(inputs.calls), job.order)


@router.get("/api/batch-tasks/{task_id}")
async def batch_task_status(task_id: UUID) -> BatchTaskState:
    return get_batch_task(task_id)


def _submit_tool_operation[T](
    name: str, arguments: dict[str, Any], execute: Callable[[], T], *, operation_id: UUID | None = None,
) -> OperationHandle[T]:
    try:
        return operation_queue.submit(name, execute, lane=tool_lane(name, arguments), operation_id=operation_id)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error


def _run_tool(
    name: str, arguments: dict[str, Any], *, include_changes: bool = False,
    progress: Callable[[int, str | None], None] | None = None,
) -> dict[str, Any]:
    """执行工具请求并记录调用结果。"""
    with record_operation(name) as operation:
        try:
            result = _invoke_tool(name, arguments, operation, include_changes=include_changes, progress=progress)
        except HTTPException as error:
            if isinstance(error.detail, dict):
                operation.error_code = error.detail["code"]
                if name in {"ae_capture_frame", "ae_export_composition"} or operation.error_code == "ae_text_justification_mismatch":
                    operation.arguments["error_details"] = {key: value for key, value in error.detail.items()
                                                            if key in {"message", "jsx_line", "native_error", "cleanup_errors",
                                                                       "render_status", "queue_index", "frame_index",
                                                                       "output_template", "render_stage", "attempts",
                                                                       "settings_kind", "invalid_settings", "available_settings", "render_templates",
                                                                       "expected_justification", "actual_justification", "native_justification"}}
            else:
                operation.error_code = "validation_error" if error.status_code == 422 else "tool_not_found"
            raise
        log_tool_result(operation, result)
        return result


def _invoke_tool(
    name: str, arguments: dict[str, Any], operation: Operation, *, include_changes: bool = False,
    progress: Callable[[int, str | None], None] | None = None,
) -> dict[str, Any]:
    if name not in TOOLS:
        raise HTTPException(404, "未注册的工具。")

    model = TOOLS[name].INPUT_MODEL
    expected_version = None
    try:
        if issubclass(model, ProjectEditArgs) or (
            "expected_version" in arguments and (name in AE_PROJECT_EDITS or issubclass(model, BatchToolArgs))
        ):
            legacy = {key: value for key, value in arguments.items() if key == "expected_version"}
            expected_version = LegacyVersion.model_validate(legacy).expected_version
            arguments = {key: value for key, value in arguments.items() if key != "expected_version"}
        inputs = model.model_validate(arguments)
    except ValidationError as error:
        raise HTTPException(422, error.errors(include_context=False, include_input=False, include_url=False)) from error

    log_tool_arguments(operation, inputs, expected_version)
    if isinstance(inputs, BatchToolArgs):
        operation.arguments["calls"] = [call.name for call in inputs.calls]
    try:
        return dispatch(name, inputs, expected_version=expected_version, include_changes=include_changes, progress=progress)
    except WorkspaceProjectNotFound as error:
        raise HTTPException(404, {"code": "workspace_not_found", "message": str(error)}) from error
    except (PremiereError, AfterEffectsError) as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except DatabaseError as error:
        raise HTTPException(503, {"code": "project_catalog_unavailable", "message": "暂时无法读取工程版本。"}) from error
