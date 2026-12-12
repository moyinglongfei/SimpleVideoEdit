from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote
from uuid import UUID, uuid4

from exceptions import PremiereError
from model.element import DownloadMediaArgs
from utils.file_names import file_type
from utils.media_cache import media_cache_directory
from tools.runtime.operation_log import log_tool_result, record_operation

from .auth import AUTH_ERRORS, finish_cookie_request, get_download_request, is_youtube_host, request_cookie_file
from .cookie import temporary_cookie_file
from .image import download_images
from .video import download_videos


def _download(args: DownloadMediaArgs, cookies: Path | None = None, *, youtube_browser_cookies: bool = False) -> dict:
    assert args.url is not None
    kind = args.kind if args.kind != "auto" else file_type(Path(unquote(args.url.path or "")))
    if args.kind == "auto" and is_youtube_host(args.url.host):
        kind = "video"
    order = ("video", "image") if kind == "video" else ("image", "video")
    downloaders = {"image": download_images, "video": download_videos}
    attempts = []
    for kind in order:
        try:
            folder = media_cache_directory(kind)
            with TemporaryDirectory(dir=folder, prefix=".download-") as directory:
                stage = Path(directory)
                incoming = stage / "incoming"
                incoming.mkdir()
                downloader_cookies = None if youtube_browser_cookies and kind == "image" else cookies
                error = downloaders[kind](str(args.url), incoming, downloader_cookies)
                files = [
                    path for path in sorted(incoming.rglob("*"))
                    if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(incoming)
                    and file_type(path) == kind and path.stat().st_size
                ]
                attempts.append({"kind": kind, "status": "partial" if files and error else "succeeded" if files else "failed",
                                 "code": error or (None if files else "no_media_found")})
                if not files:
                    continue
                ready = stage / "ready"
                ready.mkdir()
                output = folder / str(uuid4())
                results = []
                for path in files:
                    name = path.relative_to(incoming)
                    destination = ready / name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    path.rename(destination)
                    results.append({"path": str(output / name), "kind": kind, "size_bytes": destination.stat().st_size})
                ready.rename(output)
                return {"downloaded": True, "kind": kind, "files": results, "attempts": attempts}
        except OSError as error:
            raise PremiereError("media_download_storage_failed", 500, "无法写入素材下载缓存。") from error
    return {"downloaded": False, "files": [], "attempts": attempts, "error": {
        "code": "media_download_failed", "message": "未下载到可识别的图片或视频。请检查链接、网站支持情况和网络。",
    }}


def download_media(args: DownloadMediaArgs) -> dict:
    """匹配下载器或处理一次登录补交请求。"""
    if args.request_id is not None:
        return get_download_request(args.request_id)
    if args.request_cookies:
        return request_cookie_file(args, [])
    result = _download(args)
    if not result["downloaded"] and any(attempt["code"] in AUTH_ERRORS for attempt in result["attempts"]):
        return request_cookie_file(args, result["attempts"])
    return result


def retry_with_cookies(
    request_id: UUID, args: DownloadMediaArgs, contents: bytes, *, youtube_browser_cookies: bool = False,
) -> None:
    """用临时 Cookie 文件重试，日志仅记录请求和下载结果。"""
    with record_operation("premiere_download_media") as operation:
        operation.arguments = {"request_id": str(request_id), "kind": args.kind, "cookie_retry": True}
        try:
            with temporary_cookie_file(contents) as cookie_file:
                result = _download(args, cookie_file, youtube_browser_cookies=youtube_browser_cookies)
        except Exception:
            result = {"downloaded": False, "files": [], "error": {
                "code": "media_download_retry_failed", "message": "无法完成本次登录下载，请重新发起请求。",
            }}
        finish_cookie_request(request_id, result)
        log_tool_result(operation, result)


__all__ = ["download_media"]
