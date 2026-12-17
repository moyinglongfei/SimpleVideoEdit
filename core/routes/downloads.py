from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from core.operations import operation_queue
from database.connection import DatabaseError
from exceptions import PremiereError
from model.download import DownloadCookieAccepted, DownloadLogin, DownloadLoginCancelled, YoutubeLogin, YoutubeSession
from service.element.download import retry_with_cookies
from service.element.download.auth import MAX_COOKIE_BYTES, accept_cookie_file, cancel_cookie_request, list_cookie_requests
from service.element.download.cookie import youtube


router = APIRouter()


def _require_local_download_ui(request: Request) -> None:
    local_hosts = {"127.0.0.1", "::1", "localhost"}
    origin = request.headers.get("origin")
    if (request.client is None or request.client.host not in local_hosts or request.url.hostname not in local_hosts
            or (origin is None and request.method != "GET")):
        raise HTTPException(403, "请在本机前端处理下载登录。")
    if origin is not None:
        try:
            parsed = urlsplit(origin)
            same_origin = parsed.scheme == request.url.scheme and parsed.netloc.casefold() == request.url.netloc.casefold()
        except ValueError:
            same_origin = False
        if not same_origin:
            raise HTTPException(403, "请在本机前端处理下载登录。")


@router.get("/api/download-login")
def download_login_requests(request: Request) -> list[DownloadLogin]:
    _require_local_download_ui(request)
    return list_cookie_requests()


@router.post("/api/download-login/{request_id}", status_code=202, openapi_extra={
    "requestBody": {"required": True, "content": {"text/plain": {"schema": {"type": "string"}}}},
})
async def submit_download_cookies(request_id: UUID, request: Request) -> DownloadCookieAccepted:
    _require_local_download_ui(request)
    if request.headers.get("content-type", "").partition(";")[0].strip().casefold() != "text/plain":
        raise HTTPException(415, "请提交文本格式的 cookies.txt。")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_COOKIE_BYTES:
            raise HTTPException(413, "Cookie 文件太大，请仅导出目标网站的 Cookie。")
        data.extend(chunk)
    try:
        args, scoped = accept_cookie_file(request_id, bytes(data))
        operation_queue.submit(
            "download_media", lambda: retry_with_cookies(request_id, args, scoped),
            lane="local", source="download_login",
        )
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error
    return {"request_id": str(request_id), "status": "downloading"}


@router.delete("/api/download-login/{request_id}")
def decline_download_cookies(request_id: UUID, request: Request) -> DownloadLoginCancelled:
    _require_local_download_ui(request)
    try:
        return cancel_cookie_request(request_id)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error


@router.get("/api/youtube-login")
async def youtube_login_status(request: Request) -> YoutubeLogin:
    _require_local_download_ui(request)
    try:
        return await youtube.login_status()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 YouTube 登录状态。") from error


@router.post("/api/youtube-login", status_code=202)
async def start_youtube_login(request: Request, request_id: UUID | None = None) -> YoutubeSession:
    _require_local_download_ui(request)
    try:
        return youtube.start_login(request_id)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error


@router.post("/api/youtube-login/{session_id}/confirm", status_code=202)
@router.delete("/api/youtube-login/{session_id}", status_code=202)
async def decide_youtube_login(session_id: UUID, request: Request) -> YoutubeSession:
    _require_local_download_ui(request)
    try:
        return youtube.decide_login(session_id, confirmed=request.method == "POST")
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error


@router.delete("/api/youtube-login")
async def forget_youtube_login(request: Request) -> YoutubeLogin:
    _require_local_download_ui(request)
    try:
        return youtube.forget_credential()
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法清除 YouTube 登录凭据。") from error
