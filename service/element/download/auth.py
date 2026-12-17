from dataclasses import dataclass
from re import search
from threading import Lock
from time import monotonic, time
from uuid import UUID, uuid4

from core.resource_events import notify_resources
from exceptions import PremiereError
from model.pr_element import DownloadMediaArgs

_REQUEST_TTL = 30 * 60
_MAX_REQUESTS = 32
MAX_COOKIE_BYTES = 256 * 1024
AUTH_ERRORS = {"download_login_required", "download_access_denied"}


def is_youtube_host(host: str | None) -> bool:
    site = (host or "").rstrip(".").casefold()
    return site in {"youtube.com", "youtu.be"} or site.endswith(".youtube.com")


def download_error(output: bytes, default: str | None) -> str | None:
    """分类下载器输出，原始日志可能含链接凭据。"""
    if search(rb"(?i)\b(?:HTTP Error 401|401 Unauthorized|401 Client Error|authenticationerror|login required|sign in|log in|"
              rb"requires (?:a )?login|requires authentication|needs authentication|cookies are required|use --cookies)\b", output):
        return "download_login_required"
    if search(rb"(?i)\b(?:HTTP Error 403|403 Forbidden|403 Client Error|access denied)\b", output):
        return "download_access_denied"
    if search(rb"(?i)\b(?:HTTP Error 429|too many requests)\b", output):
        return "download_rate_limited"
    return default


@dataclass
class _CookieRequest:
    args: DownloadMediaArgs
    site: str
    expires: float
    status: str
    result: dict


_requests: dict[UUID, _CookieRequest] = {}
_lock = Lock()


def _collect_expired() -> None:
    now = monotonic()
    for key, request in list(_requests.items()):
        if request.status != "downloading" and request.expires <= now:
            del _requests[key]


def _get(key: UUID) -> _CookieRequest:
    _collect_expired()
    request = _requests.get(key)
    if request is None:
        raise PremiereError("download_request_not_found", 404, "下载登录请求不存在或已过期。")
    return request


def _summary(key: UUID, request: _CookieRequest) -> dict:
    return {
        "request_id": str(key), "site": request.site, "kind_hint": request.args.kind, "status": request.status,
        "browser_login": "youtube" if is_youtube_host(request.site) else None,
    }


def _public(key: UUID, request: _CookieRequest) -> dict:
    result = {**request.result, **_summary(key, request)}
    if request.status == "awaiting_cookies":
        action = "打开 YouTube 登录。" if result["browser_login"] else "提交目标网站的 cookies.txt。"
        result["message"] = "请在本机前端「工作间 → 下载登录」" + action
    elif request.status == "downloading":
        result["message"] = "已收到登录信息，正在重试下载。"
    return result


def request_cookie_file(args: DownloadMediaArgs, attempts: list[dict]) -> dict:
    assert args.url is not None and args.url.host
    with _lock:
        _collect_expired()
        for key, request in _requests.items():
            if (request.status in {"awaiting_cookies", "downloading"} and request.args.url == args.url
                    and request.args.kind == args.kind):
                return _public(key, request)
        if len(_requests) >= _MAX_REQUESTS:
            removable = next((key for key, value in _requests.items() if value.status in {"completed", "failed", "cancelled"}), None)
            if removable is None:
                raise PremiereError("download_requests_full", 409, "待处理的下载登录请求过多，请先处理现有请求。")
            del _requests[removable]
        key = uuid4()
        request = _CookieRequest(args, args.url.host, monotonic() + _REQUEST_TTL, "awaiting_cookies",
                                 {"files": [], "attempts": attempts})
        _requests[key] = request
        notify_resources("downloads")
        return _public(key, request)


def get_download_request(key: UUID) -> dict:
    with _lock:
        return _public(key, _get(key))


def list_cookie_requests() -> list[dict]:
    with _lock:
        _collect_expired()
        entries = []
        for key, request in reversed(_requests.items()):
            record = _summary(key, request)
            if request.status != "downloading":
                record["expires_in"] = max(0, request.expires - monotonic())
            if request.result.get("error"):
                record["error"] = request.result["error"]
            entries.append(record)
        return entries


def _site_cookies(raw: bytes, site: str) -> bytes:
    """只保留可用于目标网站的 Netscape Cookie。"""
    try:
        header, *lines = raw.decode("utf-8-sig").splitlines()
    except (UnicodeError, ValueError) as error:
        raise PremiereError("invalid_cookie_file", 422, "请提交 Netscape 格式的 cookies.txt。") from error
    if header.strip() not in {"# Netscape HTTP Cookie File", "# HTTP Cookie File"}:
        raise PremiereError("invalid_cookie_file", 422, "请提交 Netscape 格式的 cookies.txt。")
    site = site.rstrip(".").casefold()
    hosts = {site}
    aliases = {"youtu.be": "www.youtube.com", "b23.tv": "www.bilibili.com", "v.douyin.com": "www.douyin.com"}
    if site in aliases:
        hosts.add(aliases[site])
    records = []
    for line in lines:
        if not line.strip() or (line.startswith("#") and not line.startswith("#HttpOnly_")):
            continue
        fields = line.split("\t")
        if len(fields) != 7:
            raise PremiereError("invalid_cookie_file", 422, "cookies.txt 中存在格式不正确的记录。")
        domain, include, path, secure, expires, name, _ = fields
        domain = domain.removeprefix("#HttpOnly_").lstrip(".").casefold()
        if (include not in {"TRUE", "FALSE"} or secure not in {"TRUE", "FALSE"} or not path.startswith("/")
                or not name or "\x00" in line or (expires and (len(expires) > 18 or not expires.isascii() or not expires.isdecimal()))):
            raise PremiereError("invalid_cookie_file", 422, "cookies.txt 中存在格式不正确的记录。")
        matches = any(host == domain or (include == "TRUE" and "." in domain and host.endswith("." + domain))
                      for host in hosts)
        if matches and (not expires or int(expires) == 0 or int(expires) > time()):
            if expires == "0":
                fields[4] = ""
            records.append("\t".join(fields))
    if not records:
        raise PremiereError("cookie_site_mismatch", 422, "Cookie 文件中没有匹配该网站且未过期的记录。")
    return ("# Netscape HTTP Cookie File\n" + "\n".join(records) + "\n").encode()


def accept_cookie_file(key: UUID, raw: bytes) -> tuple[DownloadMediaArgs, bytes]:
    with _lock:
        request = _get(key)
        if request.status != "awaiting_cookies":
            raise PremiereError("download_request_not_waiting", 409, "该请求当前没有等待登录信息。")
        cookies = _site_cookies(raw, request.site)
        request.status = "downloading"
        notify_resources("downloads")
        return request.args, cookies


def finish_cookie_request(key: UUID, result: dict) -> None:
    with _lock:
        request = _get(key)
        request.status = "completed" if result["downloaded"] else "failed"
        request.expires = monotonic() + _REQUEST_TTL
        request.result = result
        notify_resources("downloads")


def cancel_cookie_request(key: UUID) -> dict:
    with _lock:
        request = _get(key)
        if request.status != "awaiting_cookies":
            raise PremiereError("download_request_not_waiting", 409, "该请求当前没有等待登录信息。")
        request.status = "cancelled"
        notify_resources("downloads")
        request.result = {"downloaded": False, "files": [], "error": {
            "code": "download_request_cancelled", "message": "用户取消了登录补交。",
        }}
        return _public(key, request)
