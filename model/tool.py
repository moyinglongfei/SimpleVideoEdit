"""工具调用和批量任务模型。"""

from typing import Any, Literal, NotRequired, TypedDict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .api import ApiError, ErrorDetail
from .pr_project import ProjectArgs
from .project import ProjectRevision


# 输入模型

# 旧版工具调用中的 `expected_version` 校验模型。
class LegacyVersion(BaseModel):
    expected_version: int = Field(ge=0, strict=True)


# 批量调用中的单个工具步骤，可在参数中引用前一步结果。
class BatchCall(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(pattern=r"\S", description="已注册的工具名称。")
    arguments: dict[str, Any] = Field(default_factory=dict, description="原工具参数。可用 {\"$ref\": \"0.clip_id\"} 引用前一步结果。")


# `batch_adjust` 工具的参数，按顺序提交一组同宿主工具调用。
class BatchToolArgs(ProjectArgs):
    sequence_id: str | None = Field(default=None, pattern=r"\S", description="供支持可选序列 ID 的工具使用的初始序列。")
    calls: list[BatchCall] = Field(min_length=1, description="按顺序执行的工具调用。第一项失败后停止。")


# `POST /api/batch-tasks` 的请求体，在批量调用参数中加入预期工程版本。
class BatchTaskArgs(BatchToolArgs):
    expected_version: int | None = Field(default=None, ge=0)


# MCP 批量任务进度查询工具的任务 ID 参数。
class BatchTaskStatusArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID = Field(description="提交批量任务后返回的任务 ID。")


# `get_queue_status` 工具的空参数模型。
class QueueStatusArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


# `list_operations` 工具的分页查询参数。
class ListOperationsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=30, ge=1, le=100)
    before_id: int | None = Field(default=None, ge=1)


# FastAPI 响应模型

# 通用工具调用及批量步骤返回的 JSON 对象，字段由各工具决定。
type ToolResult = dict[str, JsonValue]


# `GET /api/tools` 返回的单个工具说明和输入 JSON Schema。
class ToolDescriptor(TypedDict):
    name: str
    description: str
    input_schema: dict[str, JsonValue]


# 批量步骤的错误信息，包含错误码及可选的错误详情。
class BatchStepError(TypedDict):
    __pydantic_config__ = ConfigDict(extra="allow")

    code: str
    message: NotRequired[str]
    http_status: NotRequired[int]


# 批量执行中的单步状态、工具结果和错误。
class BatchStep(TypedDict):
    index: int
    name: str
    status: Literal["succeeded", "failed", "save_failed"]
    result: NotRequired[ToolResult]
    error: NotRequired[BatchStepError]


# 批量任务执行结束后的结果，包含已执行步骤和工程保存状态。
class BatchResult(TypedDict):
    results: list[BatchStep]
    skipped_count: int
    completed: bool
    failed_index: NotRequired[int]
    mutation_error: NotRequired[str]
    project_id: NotRequired[str]
    project_path: NotRequired[str]
    edit_version: NotRequired[int]
    project_changes: NotRequired[list[ProjectRevision]]
    active_sequence_id: NotRequired[str]
    workspace_switched: NotRequired[bool]
    saved: NotRequired[bool]
    save_error: NotRequired[ErrorDetail]
    catalog_error: NotRequired[str]


# 批量任务异常结束时记录的 HTTP 状态码和错误详情。
class BatchTaskError(ApiError):
    http_status: int


# 批量任务提交和状态查询共用的响应，包含进度及可选执行结果。
class BatchTaskState(TypedDict):
    task_id: str
    status: Literal["queued", "running", "completed", "failed"]
    total_steps: int
    processed_steps: int
    current_tool: str | None
    queue_order: str
    result: NotRequired[BatchResult]
    error: NotRequired[BatchTaskError]


__all__ = [
    "BatchCall",
    "BatchTaskArgs",
    "BatchTaskStatusArgs",
    "BatchToolArgs",
    "LegacyVersion",
    "ListOperationsArgs",
    "QueueStatusArgs",
]
