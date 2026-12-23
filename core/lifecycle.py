import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from database.connection import DatabaseError, initialize_database
from exceptions import AfterEffectsError, PremiereError
from service.ae.project.observer import observer as ae_observer
from service.element.download.cookie.youtube import stop_login
from service.pr.project.observer import observer as pr_observer
from tools.runtime.operation_log import record_operation

from .instance import backend_instance
from .operations import operation_queue
from .resource_events import close_resource_events, reopen_resource_events

_logger = logging.getLogger(__name__)
_uvicorn_hook_installed = False


def _install_uvicorn_shutdown_hook() -> None:
    """在 Uvicorn 开始等待连接结束之前关闭 SSE，避免触发 graceful shutdown 超时。"""
    global _uvicorn_hook_installed
    if _uvicorn_hook_installed:
        return
    try:
        import uvicorn.server
    except ImportError:
        return
    original_handle_exit = uvicorn.server.Server.handle_exit
    original_shutdown = uvicorn.server.Server.shutdown

    def handle_exit(self, sig, frame):
        close_resource_events()
        return original_handle_exit(self, sig, frame)

    async def shutdown(self, sockets=None):
        close_resource_events()
        return await original_shutdown(self, sockets=sockets)

    uvicorn.server.Server.handle_exit = handle_exit  # type: ignore[method-assign]
    uvicorn.server.Server.shutdown = shutdown  # type: ignore[method-assign]
    _uvicorn_hook_installed = True


def _sync_startup_effects(name: str) -> None:
    """启动时复用效果目录工具，桥接不可用时保留上次的目录。"""
    from tools.runtime.dispatch import TOOLS, dispatch

    read_effects = TOOLS[name]
    with record_operation(read_effects.NAME) as operation:
        try:
            dispatch(read_effects.NAME, read_effects.INPUT_MODEL())
        except (PremiereError, AfterEffectsError) as error:
            operation.error_code = error.code
            _logger.info("启动时未同步效果目录 %s（%s）", name, error.code)
        except (OSError, DatabaseError):
            operation.error_code = "effect_catalog_storage_failed"
            _logger.exception("启动时无法更新效果目录 %s", name)
        else:
            operation.status = "succeeded"
            operation.error_code = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    """初始化后端。各宿主的启动流程随后按需挂载自己的观察器。"""
    _install_uvicorn_shutdown_hook()
    reopen_resource_events()
    with backend_instance():
        await asyncio.to_thread(initialize_database)
        async with operation_queue.lifespan(), pr_observer.lifespan(), ae_observer.lifespan():
            pr_effects = operation_queue.submit(
                "pr_read_effects", lambda: _sync_startup_effects("pr_read_effects"), lane="premiere", source="startup",
            )
            ae_effects = operation_queue.submit(
                "ae_read_effects", lambda: _sync_startup_effects("ae_read_effects"), lane="after_effects", source="startup",
            )
            await asyncio.gather(pr_effects.wait(), ae_effects.wait())
            try:
                yield
            finally:
                close_resource_events()
                await stop_login()
