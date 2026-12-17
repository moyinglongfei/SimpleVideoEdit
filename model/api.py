from typing import Literal, NotRequired, TypedDict

from pydantic import ConfigDict, JsonValue


# FastAPI 响应模型

# `GET /api/health` 的健康检查响应。
class HealthStatus(TypedDict):
    status: Literal["ok"]


# 各路由共用的业务错误详情，允许附带工程版本等上下文。
class ErrorDetail(TypedDict):
    __pydantic_config__ = ConfigDict(extra="allow")

    code: str
    message: str


# 请求参数验证失败时返回的单项问题，描述出错位置和原因。
class ValidationIssue(TypedDict):
    __pydantic_config__ = ConfigDict(extra="allow")

    loc: list[str | int]
    msg: str
    type: str
    input: NotRequired[JsonValue]


# FastAPI 路由共用的 HTTP 错误响应，`detail` 支持文本、业务错误对象或校验问题列表。
class ApiError(TypedDict):
    detail: str | ErrorDetail | list[ValidationIssue]
