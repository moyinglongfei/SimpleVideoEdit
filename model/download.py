from typing import Literal, NotRequired, TypedDict

from .api import ErrorDetail


# FastAPI 响应模型

DownloadLoginStatus = Literal["awaiting_cookies", "downloading", "completed", "failed", "cancelled"]
YoutubeSessionStatus = Literal[
    "opening", "awaiting_confirmation", "saving", "retrying_download", "cancelling", "cancelled", "failed", "completed",
]


# 提交下载 Cookie 后的 202 响应，表示请求已进入下载重试。
class DownloadCookieAccepted(TypedDict):
    request_id: str
    status: Literal["downloading"]


# `GET /api/download-login` 返回的单个下载登录请求及其状态。
class DownloadLogin(TypedDict):
    request_id: str
    site: str
    kind_hint: str | None
    status: DownloadLoginStatus
    browser_login: Literal["youtube"] | None
    expires_in: NotRequired[float]
    error: NotRequired[ErrorDetail]


# 取消下载登录请求后的响应，包含取消状态和错误说明。
class DownloadLoginCancelled(DownloadLogin):
    downloaded: Literal[False]
    files: list[str]


# YouTube 登录的启动、确认和取消接口共用的会话状态。
class YoutubeSession(TypedDict):
    session_id: str
    status: YoutubeSessionStatus
    message: str | None


# 读取 YouTube 登录状态和清除凭据后共用的响应。
class YoutubeLogin(TypedDict):
    credential_updated_at: str | None
    session: YoutubeSession | None
