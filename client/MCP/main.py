import argparse
import asyncio
import logging
import os
import subprocess
import sys
import warnings
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Resource

from .notifications import Notifications
from .script_context import SCRIPT_UPDATE, ScriptContext, compare_scripts, script_resource
from .tool_calls import OPERATION_TIMEOUT, create_tool_handlers
from .tool_notifications import ToolNotifications

_logger = logging.getLogger(__name__)
HostScope = Literal["all", "pr", "ae"]


def create_server(
    backend: httpx.AsyncClient,
    *,
    instructions: str,
    pr_instructions: str = "",
    ae_instructions: str = "",
    host: HostScope = "all",
    start_premiere: bool = False,
    start_ae: bool = False,
) -> Server:
    script_api = "api/workspace/scripts"
    notifications = Notifications(backend)
    notifications.mount(
        Resource(uri="simple-video-edit://workspace/scripts", name="workspace_scripts", mime_type="application/json",
                 description="当前工作间的 PR、AE 脚本、条目和画面布局。"),
        script_api, resource_keys=("workspace", "scripts", "layout", "project"), format_content=script_resource,
    )
    tool_notifications = ToolNotifications(backend)
    scripts = ScriptContext(tool_notifications.mount(SCRIPT_UPDATE, script_api, compare=compare_scripts))
    list_tools, call_tool = create_tool_handlers(
        backend, scripts, notifications, tool_notifications,
        pr_instructions=pr_instructions if host in ("all", "pr") else "",
        ae_instructions=ae_instructions if host in ("all", "ae") else "",
        host=host,
    )

    async def start_app(tool: str, app: str, bridge: str) -> None:
        try:
            response = await backend.post(f"api/tools/{tool}/invoke", json={}, timeout=OPERATION_TIMEOUT)
            response.raise_for_status()
            state = response.json()
        except (httpx.HTTPError, ValueError) as error:
            _logger.warning("MCP 自动启动 %s 失败：%s", app, error)
            return
        if not isinstance(state, dict) or state.get("bridge_ready") is not True:
            _logger.warning("MCP 启动 %s 后，%s 尚未就绪。", app, bridge)

    @asynccontextmanager
    async def lifespan(_: Server):
        async with notifications.lifespan():
            startup = []
            if start_premiere:
                startup.append(asyncio.create_task(
                    start_app("pr_start_app", "Premiere Pro", "Pymiere Link"), name="premiere-startup",
                ))
            if start_ae:
                startup.append(asyncio.create_task(
                    start_app("ae_start_app", "After Effects", "AE Link"), name="after-effects-startup",
                ))
            try:
                yield
            finally:
                for task in startup:
                    task.cancel()
                await asyncio.gather(*startup, return_exceptions=True)

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=r".*logging capability is deprecated.*")
        return Server(
            "simple-video-edit",
            instructions=instructions,
            lifespan=lifespan,
            on_list_tools=list_tools,
            on_call_tool=call_tool,
            on_list_resources=notifications.list_resources,
            on_read_resource=notifications.read_resource,
            on_subscribe_resource=notifications.subscribe,
            on_unsubscribe_resource=notifications.unsubscribe,
            on_subscriptions_listen=notifications.listen,
            on_set_logging_level=notifications.set_logging_level,
        )


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _local_backend_address(base_url: str) -> tuple[str, int] | None:
    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "http" or host not in _LOCAL_HOSTS:
        return None
    return (parsed.hostname or "127.0.0.1"), (parsed.port or 80)


async def _backend_healthy(backend: httpx.AsyncClient) -> bool:
    try:
        response = await backend.get("api/health", timeout=1.5)
        return response.is_success
    except httpx.HTTPError:
        return False


def _spawn_local_backend(host: str, port: int) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    root_str = str(_PROJECT_ROOT)
    env["PYTHONPATH"] = f"{root_str}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else root_str
    kwargs: dict = {
        "cwd": root_str,
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(
        [sys.executable, "-m", "core", "--host", host, "--port", str(port)],
        **kwargs,
    )


def _stop_backend(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    with suppress(OSError):
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        with suppress(OSError):
            proc.kill()
        with suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=2)


async def _ensure_backend(
    backend: httpx.AsyncClient, base_url: str, *, auto_start: bool, wait_seconds: float = 15.0,
) -> subprocess.Popen[bytes] | None:
    """确认后端可用；若为本机地址且未运行，按需自动在后台拉起并等待就绪。"""
    if await _backend_healthy(backend):
        return None
    if not auto_start:
        return None
    address = _local_backend_address(base_url)
    if address is None:
        return None

    host, port = address
    _logger.info("未检测到运行中的本地后端，正在自动启动 %s:%s", host, port)
    proc = _spawn_local_backend(host, port)
    deadline = asyncio.get_running_loop().time() + wait_seconds
    while asyncio.get_running_loop().time() < deadline:
        if await _backend_healthy(backend):
            return proc if proc.poll() is None else None
        if proc.poll() is not None:
            # 若与外部启动撞锁退出，再确认一次目标地址是否已经就绪
            if await _backend_healthy(backend):
                return None
            raise RuntimeError(f"自动启动本地后端失败（退出码 {proc.returncode}），请检查端口或已有实例。")
        await asyncio.sleep(0.25)

    _stop_backend(proc)
    raise RuntimeError(f"等待本地后端 {base_url} 启动超时（>{wait_seconds:.0f}s）。")


async def serve(
    base_url: str,
    *,
    host: HostScope = "all",
    start_premiere: bool = False,
    start_ae: bool = False,
    auto_start_backend: bool = True,
) -> None:
    """通过 stdio 提供工具，复用或按需自动拉起指定地址的 FastAPI。"""
    owned_backend: subprocess.Popen[bytes] | None = None
    try:
        async with httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(90, connect=3),
                                     trust_env=False) as backend:
            owned_backend = await _ensure_backend(backend, base_url, auto_start=auto_start_backend)
            response = await backend.get("api/preferences/current/instructions", timeout=8)
            response.raise_for_status()
            prompt_data = response.json()
            instructions = prompt_data.get("instructions")
            pr_instructions = prompt_data.get("pr_instructions", "")
            ae_instructions = prompt_data.get("ae_instructions", "")
            if not isinstance(instructions, str) or not isinstance(pr_instructions, str) or not isinstance(ae_instructions, str):
                raise RuntimeError("后端未返回有效的 MCP 提示词预设。")
            server = create_server(
                backend,
                instructions=instructions,
                pr_instructions=pr_instructions,
                ae_instructions=ae_instructions,
                host=host,
                start_premiere=start_premiere,
                start_ae=start_ae,
            )
            async with stdio_server() as (reader, writer):
                await server.run(reader, writer, server.create_initialization_options())
    finally:
        _stop_backend(owned_backend)


def main() -> None:
    """MCP 主入口。读取后端地址及宿主启动选项。"""
    parser = argparse.ArgumentParser(description="SimpleVideoEdit MCP 服务")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="现有 FastAPI 的地址。")
    parser.add_argument("--host", choices=("all", "pr", "ae"), default="all",
                        help="按需暴露工具宿主范围：all（默认全部）、pr（仅 PR 与通用工具）、ae（仅 AE 与通用工具）。")
    parser.add_argument("--start-premiere", action="store_true", help="MCP 启动时让后端启动 Premiere Pro。")
    parser.add_argument("--start-ae", action="store_true", help="MCP 启动时让后端启动 After Effects。")
    parser.add_argument("--no-auto-start-backend", action="store_true",
                        help="禁用本地后端未运行时自动拉起 FastAPI 的行为。")
    options = parser.parse_args()
    asyncio.run(serve(
        options.base_url,
        host=options.host,
        start_premiere=options.start_premiere,
        start_ae=options.start_ae,
        auto_start_backend=not options.no_auto_start_backend,
    ))


if __name__ == "__main__":
    main()
