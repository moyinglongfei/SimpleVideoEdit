import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from database.connection import initialize_database
from exceptions import PremiereError
from service.element.download.cookie.youtube import stop_login
from service.project.observer import observe_projects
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
    """取得单实例锁后初始化后端并启动工程观察。"""
    with backend_instance():
        async with operation_queue.lifespan():
            await asyncio.to_thread(initialize_database)
            await asyncio.to_thread(restore_workspace)
            await operation_queue.submit("premiere_read_effects", _sync_startup_effects, source="startup").wait()
            stop = asyncio.Event()
            observer = asyncio.create_task(observe_projects(stop), name="premiere-project-observer")
            try:
                yield
            finally:
                stop.set()
                try:
                    await stop_login()
                finally:
                    await observer
