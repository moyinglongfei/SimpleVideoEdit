"""工具调用和批量任务请求模型。"""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .pr_project import ProjectArgs


class LegacyVersion(BaseModel):
    expected_version: int = Field(ge=0, strict=True)


class BatchCall(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(pattern=r"\S", description="已注册的工具名称。")
    arguments: dict[str, Any] = Field(default_factory=dict, description="原工具参数。可用 {\"$ref\": \"0.clip_id\"} 引用前一步结果。")


class BatchToolArgs(ProjectArgs):
    sequence_id: str | None = Field(default=None, pattern=r"\S", description="供支持可选序列 ID 的工具使用的初始序列。")
    calls: list[BatchCall] = Field(min_length=1, description="按顺序执行的工具调用。第一项失败后停止。")


class BatchTaskArgs(BatchToolArgs):
    expected_version: int | None = Field(default=None, ge=0)


class BatchTaskStatusArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID = Field(description="提交批量任务后返回的任务 ID。")


class QueueStatusArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListOperationsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=30, ge=1, le=100)
    before_id: int | None = Field(default=None, ge=1)


__all__ = [
    "BatchCall",
    "BatchTaskArgs",
    "BatchTaskStatusArgs",
    "BatchToolArgs",
    "LegacyVersion",
    "ListOperationsArgs",
    "QueueStatusArgs",
]
