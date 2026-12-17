from typing import Literal, TypedDict

from pydantic import ConfigDict, JsonValue


# FastAPI 响应模型

# 操作记录保留的工具参数，可附带转场变更。
class OperationArguments(TypedDict, total=False):
    __pydantic_config__ = ConfigDict(extra="allow")

    transition_changes: list[JsonValue]


# 操作历史接口和 PR 工程详情共用的单条操作记录。
class OperationRecord(TypedDict):
    id: int
    action: str
    started_at: str
    finished_at: str
    project_path: str | None
    status: Literal["succeeded", "failed", "save_failed"]
    error_code: str | None
    arguments: OperationArguments


# 队列快照中的操作标识和提交时间，运行中的操作另外带开始时间。
class QueuedOperation(TypedDict):
    operation_id: str
    name: str
    source: str
    submitted_at: str
    started_at: str | None


# 队列快照中等待执行的操作，附带当前排队位置。
class PendingOperation(QueuedOperation):
    position: int


# 单个执行通道的待处理列表和运行中列表。
class OperationLane(TypedDict):
    pending: list[PendingOperation]
    running: list[QueuedOperation]


# `GET /api/premiere-queue` 的响应，汇总 PR、AE 和本地执行通道。
class QueueStatus(TypedDict):
    premiere: OperationLane
    after_effects: OperationLane
    local: OperationLane
