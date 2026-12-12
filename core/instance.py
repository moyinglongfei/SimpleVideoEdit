import errno
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import gettempdir

from database import connection


class BackendAlreadyRunning(RuntimeError):
    """同一资源已由其他 FastAPI 进程占用。"""


@contextmanager
def _file_lock(path: Path, resource: str) -> Iterator[None]:
    with path.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno in {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK}:
                raise BackendAlreadyRunning(f"已有后端在跑，正在占用{resource}。") from None
            raise
        yield


@contextmanager
def _premiere_lock(role: str) -> Iterator[None]:
    # 当前所有后端共用本机的 Premiere Link。
    name = f"SimpleVideoEdit-Premiere-{role}"
    if os.name != "nt":
        with _file_lock(Path(gettempdir()) / f"{name}.lock", "本机 Premiere"):
            yield
        return

    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    handle = create(None, False, f"Global\\{name}")
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        if error == 183:  # ERROR_ALREADY_EXISTS
            raise BackendAlreadyRunning("已有后端在跑，正在占用本机 Premiere。")
        yield
    finally:
        close(handle)


@contextmanager
def backend_instance() -> Iterator[None]:
    """在 FastAPI 生命周期内占用本机 Premiere 和指定 SQLite。"""
    database = connection.DATABASE_PATH.resolve()
    with _premiere_lock("server"), _file_lock(database.with_name(database.name + ".owner.lock"), "这个 SQLite 数据库"):
        yield


@contextmanager
def backend_launcher() -> Iterator[None]:
    """在 Uvicorn 绑定端口或启动热重载子进程前检查资源。"""
    with _premiere_lock("launcher"):
        with backend_instance():
            pass
        yield
