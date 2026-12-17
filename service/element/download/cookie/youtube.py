import asyncio
import logging
import os
import re
import socket
import sys
from concurrent.futures import Future
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from playwright.async_api import Cookie, Error as PlaywrightError, async_playwright

from core.resource_events import notify_resources
from core.operations import operation_queue
from database.connection import DatabaseError
from database.repositories import download_credentials
from exceptions import PremiereError

from ..auth import MAX_COOKIE_BYTES, accept_cookie_file, get_download_request
from . import decrypt_cookies, encrypt_cookies

_PROVIDER = "youtube"
_HOME = "https://www.youtube.com/"
_ROBOTS = _HOME + "robots.txt"
_AUTH_COOKIES = {"SAPISID", "__Secure-1PAPISID", "__Secure-3PAPISID"}
_logger = logging.getLogger(__name__)


@dataclass
class _Login:
    request_id: UUID | None
    session_id: UUID = field(default_factory=uuid4)
    decision: Future[bool] = field(default_factory=Future)
    status: str = "opening"
    message: str | None = None
    task: asyncio.Task[None] | None = None


_login: _Login | None = None


def read_saved_cookies() -> bytes | None:
    if sys.platform != "win32":
        return None
    try:
        ciphertext = download_credentials.read_credential(_PROVIDER)
        return decrypt_cookies(ciphertext) if ciphertext else None
    except (DatabaseError, OSError):
        return None


def _netscape_cookies(cookies: list[Cookie]) -> bytes:
    lines = ["# Netscape HTTP Cookie File"]
    names = set()
    now = time()
    for cookie in cookies:
        domain, path, name, value = (cookie[key] for key in ("domain", "path", "name", "value"))
        site = domain.lstrip(".").casefold()
        expires = cookie["expires"]
        if (site != "youtube.com" and not site.endswith(".youtube.com")) or cookie.get("partitionKey"):
            continue
        if (0 < expires <= now) or not name or any(char in domain + path + name + value for char in "\0\r\n\t"):
            continue
        lines.append("\t".join((
            "#HttpOnly_" + domain if cookie["httpOnly"] else domain,
            "TRUE" if domain.startswith(".") else "FALSE",
            path, "TRUE" if cookie["secure"] else "FALSE", str(int(expires)) if expires > 0 else "", name, value,
        )))
        if value:
            names.add(name)
    if "LOGIN_INFO" not in names or not names & _AUTH_COOKIES:
        raise PremiereError("youtube_login_not_confirmed", 409, "没有读到有效的 YouTube 登录。请重新打开窗口，确认 YouTube 已显示登录头像后再确认。")
    contents = ("\n".join(lines) + "\n").encode()
    if len(contents) > MAX_COOKIE_BYTES:
        raise PremiereError("youtube_cookies_too_large", 422, "YouTube 登录凭据超过允许大小，请重新登录。")
    return contents


def _chrome_executable() -> Path:
    import winreg

    app_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        with suppress(OSError):
            with winreg.OpenKey(root, app_path) as key:
                value, _ = winreg.QueryValueEx(key, None)
            path = Path(os.path.expandvars(value))
            if path.is_file():
                return path
    for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if folder := os.environ.get(variable):
            path = Path(folder) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if path.is_file():
                return path
    raise PremiereError("youtube_browser_unavailable", 503, "找不到系统 Chrome，请确认本机已安装 Google Chrome。")


async def _chrome_endpoint(stderr: asyncio.StreamReader, port: int) -> str:
    pattern = re.compile(fr"DevTools listening on (ws://127\.0\.0\.1:{port}/devtools/browser/[a-f0-9-]+)")
    while line := await stderr.readline():
        if match := pattern.fullmatch(line.decode(errors="replace").strip()):
            return match[1]
    raise PremiereError("youtube_browser_unavailable", 503, "系统 Chrome 未启动本机调试连接，请重新打开登录。")


async def _initial_tab(port: int) -> str:
    async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
        while True:
            response = await client.get(f"http://127.0.0.1:{port}/json/list")
            response.raise_for_status()
            pages = [target for target in response.json() if target["type"] == "page"]
            if len(pages) == 1:
                return pages[0]["id"]
            for target in pages:
                if target["url"] == _HOME:
                    return target["id"]
            await asyncio.sleep(0.1)


async def _read_from_tab(endpoint: str, target_id: str) -> bytes:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect_over_cdp(endpoint, is_local=True, no_defaults=True, timeout=10_000)
        try:
            for context in browser.contexts:
                for page in context.pages:
                    session = await context.new_cdp_session(page)
                    info = await session.send("Target.getTargetInfo")
                    if info["targetInfo"]["targetId"] != target_id:
                        await session.detach()
                        continue
                    current_url = urlsplit(page.url)
                    if current_url.scheme != "https" or current_url.hostname != "www.youtube.com":
                        raise PremiereError("youtube_login_in_progress", 409, "Google 登录尚未返回 YouTube，请重新登录并等页面跳回 YouTube。")
                    response = await page.goto(_ROBOTS, wait_until="domcontentloaded", timeout=15_000)
                    if response is None or not response.ok or page.url != _ROBOTS:
                        raise PremiereError("youtube_cookie_page_unavailable", 503, "无法打开 YouTube Cookie 确认页，请检查网络后重试。")
                    # 使用原标签页的 CDP 会话读取隐身 Cookie，而非默认配置的 Cookie。
                    result = await session.send("Network.getCookies", {"urls": [_HOME, _ROBOTS]})
                    return _netscape_cookies(result["cookies"])
            raise PremiereError("youtube_browser_closed", 409, "原 YouTube 标签页已关闭，请重新打开登录。")
        finally:
            with suppress(PlaywrightError, TimeoutError):
                async with asyncio.timeout(3):
                    session = await browser.new_browser_cdp_session()
                    await session.send("Browser.close")


def _browser_ready(login: _Login) -> None:
    if login.status == "opening":
        login.status = "awaiting_confirmation"
        notify_resources("youtube")


async def _capture(login: _Login, backend_loop: asyncio.AbstractEventLoop) -> bytes | None:
    decision = asyncio.wrap_future(login.decision)
    executable = _chrome_executable()
    with TemporaryDirectory(prefix="simplevideoedit-chrome-") as profile:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        try:
            chrome = await asyncio.create_subprocess_exec(
                str(executable), f"--user-data-dir={profile}", "--incognito",
                f"--remote-debugging-port={port}", "--no-first-run", "--no-default-browser-check", _HOME,
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
            )
        except OSError as error:
            raise PremiereError("youtube_browser_unavailable", 503, "无法启动系统 Chrome。") from error
        assert chrome.stderr is not None

        exited = asyncio.create_task(chrome.wait())
        drain = None
        try:
            try:
                async with asyncio.timeout(12):
                    endpoint = await _chrome_endpoint(chrome.stderr, port)
                    drain = asyncio.create_task(_discard_stderr(chrome.stderr))
                    target_id = await _initial_tab(port)
            except (OSError, TimeoutError, httpx.HTTPError) as error:
                raise PremiereError("youtube_browser_unavailable", 503, "系统 Chrome 未就绪，请关闭临时窗口后重试。") from error
            backend_loop.call_soon_threadsafe(_browser_ready, login)
            done, _ = await asyncio.wait((decision, exited), timeout=600, return_when=asyncio.FIRST_COMPLETED)
            if decision in done and not decision.result():
                return None
            if exited in done:
                raise PremiereError("youtube_browser_closed", 409, "临时浏览器已关闭，请重新打开登录。")
            if not done:
                raise PremiereError("youtube_login_timeout", 408, "登录等待超过 10 分钟，请重新打开登录。")
            return await _read_from_tab(endpoint, target_id)
        finally:
            if chrome.returncode is None:
                try:
                    await asyncio.wait_for(asyncio.shield(exited), timeout=2)
                except TimeoutError:
                    with suppress(ProcessLookupError):
                        chrome.terminate()
            await exited
            if drain is not None:
                drain.cancel()
                with suppress(asyncio.CancelledError):
                    await drain


async def _discard_stderr(stderr: asyncio.StreamReader) -> None:
    while await stderr.read(65536):
        pass


def _capture_in_thread(login: _Login, backend_loop: asyncio.AbstractEventLoop) -> bytes | None:
    # Windows 上 uvicorn --reload 的 Selector 循环不支持 Playwright 所需的子进程。
    with asyncio.Runner(loop_factory=asyncio.ProactorEventLoop) as runner:
        return runner.run(_capture(login, backend_loop))


async def _run_login(login: _Login) -> None:
    try:
        contents = await asyncio.to_thread(_capture_in_thread, login, asyncio.get_running_loop())
        if contents is None:
            login.status = "cancelled"
            notify_resources("youtube")
            return
        await asyncio.to_thread(lambda: download_credentials.save_credential(_PROVIDER, encrypt_cookies(contents)))
    except Exception as error:
        if login.status == "cancelling":
            login.status = "cancelled"
            notify_resources("youtube")
            return
        login.status = "failed"
        notify_resources("youtube")
        if isinstance(error, PremiereError):
            login.message = str(error)
        else:
            _logger.warning("YouTube 登录失败（%s）", type(error).__name__)
            login.message = "无法打开或读取 YouTube 登录页，请检查浏览器和网络。" if isinstance(error, PlaywrightError) else "无法保存 YouTube 登录凭据，请重新尝试。"
        return

    try:
        if (request_id := login.request_id) is not None:
            from .. import retry_with_cookies

            args, scoped = accept_cookie_file(request_id, contents)
            login.status = "retrying_download"
            notify_resources("youtube")
            await operation_queue.submit(
                "download_media", lambda: retry_with_cookies(request_id, args, scoped, youtube_browser_cookies=True),
                lane="local", source="download_login",
            ).wait()
    except PremiereError:
        login.message = "已保存 YouTube 登录。原下载请求暂时无法重试，请重新发起下载。"
    finally:
        login.status = "completed"
        notify_resources("youtube")


def _public(login: _Login) -> dict:
    return {"session_id": str(login.session_id), "status": login.status, "message": login.message}


async def login_status() -> dict:
    updated_at = await asyncio.to_thread(download_credentials.credential_updated_at, _PROVIDER)
    return {"credential_updated_at": updated_at, "session": _public(_login) if _login else None}


def start_login(request_id: UUID | None) -> dict:
    global _login
    if sys.platform != "win32":
        raise PremiereError("youtube_login_unsupported", 503, "当前的 YouTube 登录凭据加密需要 Windows。")
    if _login and _login.task and not _login.task.done():
        raise PremiereError("youtube_login_active", 409, "已有一个 YouTube 登录流程正在运行。")
    if request_id is not None:
        request = get_download_request(request_id)
        if request["browser_login"] != _PROVIDER or request["status"] != "awaiting_cookies":
            raise PremiereError("youtube_request_not_waiting", 409, "该请求当前没有等待 YouTube 登录。")
    login = _Login(request_id)
    login.task = asyncio.create_task(_run_login(login), name="youtube-login")
    _login = login
    notify_resources("youtube")
    return _public(login)


def decide_login(session_id: UUID, confirmed: bool) -> dict:
    login = _login
    if login is None or login.session_id != session_id:
        raise PremiereError("youtube_login_not_found", 404, "找不到该 YouTube 登录会话。")
    allowed = {"awaiting_confirmation"} if confirmed else {"opening", "awaiting_confirmation"}
    if login.status not in allowed:
        raise PremiereError("youtube_login_not_ready", 409, "该 YouTube 登录当前不能执行此操作。")
    login.status = "saving" if confirmed else "cancelling"
    notify_resources("youtube")
    login.decision.set_result(confirmed)
    return _public(login)


def forget_credential() -> dict:
    global _login
    if _login and _login.task and not _login.task.done():
        raise PremiereError("youtube_login_active", 409, "请先结束当前 YouTube 登录流程。")
    download_credentials.delete_credential(_PROVIDER)
    _login = None
    notify_resources("youtube")
    return {"credential_updated_at": None, "session": None}


async def stop_login() -> None:
    global _login
    if _login and _login.task and not _login.task.done():
        if not _login.decision.done():
            _login.status = "cancelling"
            _login.decision.set_result(False)
        await _login.task
    _login = None
    notify_resources("youtube")
