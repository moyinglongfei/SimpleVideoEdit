import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from database.connection import initialize_database
from exceptions import PremiereError
from service.ae.project.observer import observer as ae_observer
from service.element.download.cookie.youtube import stop_login
from service.pr.project.observer import observer as pr_observer
from tools.runtime.operation_log import record_operation

from .instance import backend_instance
from .operations import operation_queue
from .workspace import restore_workspace

_logger = logging.getLogger(__name__)


def _sync_startup_effects() -> None:
    """启动时复用效果目录工具，桥接不可用时保留上次的目录。"""
    from tools.runtime.dispatch import TOOLS, dispatch

    read_effects = TOOLS["premiere_read_effects"]
    with record_operation(read_effects.NAME) as operation:
        try:
            dispatch(read_effects.NAME, read_effects.INPUT_MODEL())
        except PremiereError as error:
            operation.error_code = error.code
            _logger.info("启动时未同步 Premiere 效果目录（%s）", error.code)
        else:
            operation.status = "succeeded"
            operation.error_code = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    """初始化后端。各宿主的启动流程随后按需挂载自己的观察器。"""
    with backend_instance():
        async with operation_queue.lifespan(), pr_observer.lifespan(), ae_observer.lifespan():
            await asyncio.to_thread(initialize_database)
            await asyncio.to_thread(restore_workspace)
            await operation_queue.submit("premiere_read_effects", _sync_startup_effects, source="startup").wait()
            try:
                yield
            finally:
                await stop_login()
