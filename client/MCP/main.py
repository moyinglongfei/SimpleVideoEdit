import argparse
import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Resource

from .notifications import Notifications
from .script_context import SCRIPT_UPDATE, ScriptContext, compare_scripts, script_resource
from .tool_calls import OPERATION_TIMEOUT, create_tool_handlers
from .tool_notifications import ToolNotifications

_logger = logging.getLogger(__name__)


def create_server(backend: httpx.AsyncClient, *, instructions: str, start_premiere: bool = False, start_ae: bool = False) -> Server:
    script_api = "api/workspace/scripts"
    notifications = Notifications(backend)
    notifications.mount(
        Resource(uri="simple-video-edit://workspace/scripts", name="workspace_scripts", mime_type="application/json",
                 description="当前工作间的 PR、AE 脚本、条目和画面布局。"),
        script_api, resource_keys=("workspace", "scripts", "layout", "project"), format_content=script_resource,
    )
    tool_notifications = ToolNotifications(backend)
    scripts = ScriptContext(tool_notifications.mount(SCRIPT_UPDATE, script_api, compare=compare_scripts))
    list_tools, call_tool = create_tool_handlers(backend, scripts, notifications, tool_notifications)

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


async def serve(base_url: str, *, start_premiere: bool = False, start_ae: bool = False) -> None:
    """通过 stdio 提供工具，复用指定地址的 FastAPI。"""
    async with httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(90, connect=3),
                                 trust_env=False) as backend:
        response = await backend.get("api/preferences/current/instructions", timeout=8)
        response.raise_for_status()
        instructions = response.json().get("instructions")
        if not isinstance(instructions, str):
            raise RuntimeError("后端未返回有效的 MCP 提示词预设。")
        server = create_server(backend, instructions=instructions, start_premiere=start_premiere, start_ae=start_ae)
        async with stdio_server() as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options())


def main() -> None:
    """MCP 主入口。读取后端地址及宿主启动选项。"""
    parser = argparse.ArgumentParser(description="SimpleVideoEdit MCP 服务")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="现有 FastAPI 的地址。")
    parser.add_argument("--start-premiere", action="store_true", help="MCP 启动时让后端启动 Premiere Pro。")
    parser.add_argument("--start-ae", action="store_true", help="MCP 启动时让后端启动 After Effects。")
    options = parser.parse_args()
    asyncio.run(serve(options.base_url, start_premiere=options.start_premiere, start_ae=options.start_ae))


if __name__ == "__main__":
    main()
