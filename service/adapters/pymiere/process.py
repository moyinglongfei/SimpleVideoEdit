import ctypes
import os
import re
import subprocess
from contextlib import suppress
from ctypes import wintypes
from pathlib import Path
from time import monotonic, sleep

from pymiere.exe_utils import PREMIERE_PROCESS_NAME, WINDOWS_SYSTEM, get_last_premiere_exe, is_premiere_running

from exceptions import PremiereError

from .connection import run_observation


def _windows_premiere_pids() -> list[int]:
    class ProcessEntry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
            ("heap_id", ctypes.c_size_t), ("module_id", wintypes.DWORD), ("threads", wintypes.DWORD),
            ("parent_pid", wintypes.DWORD), ("base_priority", wintypes.LONG), ("flags", wintypes.DWORD),
            ("exe_name", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    snapshot = kernel.CreateToolhelp32Snapshot
    snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    snapshot.restype = wintypes.HANDLE
    first, next_entry = kernel.Process32FirstW, kernel.Process32NextW
    for read in (first, next_entry):
        read.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessEntry))
        read.restype = wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    handle = snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    pids = []
    try:
        entry = ProcessEntry()
        entry.size = ctypes.sizeof(entry)
        found = first(handle, ctypes.byref(entry))
        while found:
            if entry.exe_name.casefold() == PREMIERE_PROCESS_NAME:
                pids.append(entry.pid)
            found = next_entry(handle, ctypes.byref(entry))
        if (error := ctypes.get_last_error()) != 18:  # ERROR_NO_MORE_FILES
            raise ctypes.WinError(error)
    finally:
        close(handle)
    return pids


def premiere_pid() -> int | None:
    """定位本机 Premiere 进程。"""
    try:
        if not WINDOWS_SYSTEM:
            running, pid = is_premiere_running()
            return pid if running else None
        pids = _windows_premiere_pids()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise PremiereError("premiere_process_unavailable", 503, "无法查询 Premiere 进程状态。") from error
    if len(pids) > 1:
        raise PremiereError("multiple_premiere_processes", 409, "检测到多个 Premiere 进程，无法确定控制目标。")
    return pids[0] if pids else None


def _installed_premiere() -> Path:
    if WINDOWS_SYSTEM:
        installations = _registered_windows_installations()
        if installations:
            return installations[0]
    with suppress(OSError, ValueError, IndexError, KeyError, TypeError, subprocess.SubprocessError):
        application = Path(get_last_premiere_exe())
        if application.exists():
            return application
    if WINDOWS_SYSTEM:
        # Creative Cloud 的注册表项缺失时，查找默认安装目录。
        adobe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Adobe"
        candidates = sorted(adobe.glob("Adobe Premiere Pro */Adobe Premiere Pro.exe"), reverse=True)
        if candidates:
            return candidates[0]
    raise PremiereError("premiere_not_installed", 503, "找不到已安装的 Adobe Premiere Pro。")


def _registered_windows_installations() -> list[Path]:
    import winreg

    uninstall_key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    installations = {}
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        access = winreg.KEY_READ | view
        with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, uninstall_key, 0, access) as parent:
            for index in range(winreg.QueryInfoKey(parent)[0]):
                with suppress(OSError):
                    key_name = winreg.EnumKey(parent, index)
                    with winreg.OpenKey(parent, key_name, 0, access) as entry:
                        name = str(winreg.QueryValueEx(entry, "DisplayName")[0])
                        if not name.casefold().startswith("adobe premiere pro"):
                            continue
                        path = Path(os.path.expandvars(str(winreg.QueryValueEx(entry, "InstallLocation")[0]).strip(' "')))
                        version = str(winreg.QueryValueEx(entry, "DisplayVersion")[0])
                        year = name.split()[-1]
                        for folder in (path, path / name, path / f"Adobe Premiere Pro {year}"):
                            executable = folder / "Adobe Premiere Pro.exe"
                            if executable.is_absolute() and executable.is_file():
                                installations[executable] = tuple(int(piece) for piece in re.findall(r"\d+", version))
    return sorted(installations, key=installations.__getitem__, reverse=True)


def launch_premiere() -> int:
    application = _installed_premiere()
    try:
        if WINDOWS_SYSTEM:
            subprocess.Popen([str(application)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=subprocess.DETACHED_PROCESS)
        else:
            subprocess.run(["open", str(application)], check=True, timeout=8, capture_output=True)
    except (OSError, subprocess.SubprocessError) as error:
        raise PremiereError("premiere_start_failed", 503, "无法启动 Adobe Premiere Pro。") from error
    deadline = monotonic() + 12
    while monotonic() < deadline:
        if (pid := premiere_pid()) is not None:
            return pid
        sleep(0.4)
    raise PremiereError("premiere_start_timeout", 504, "等待 Premiere 进程启动超时。")


def wait_for_bridge(seconds: float) -> bool:
    deadline = monotonic() + seconds
    while True:
        with suppress(PremiereError):
            version = run_observation("ExtendJSON.stringify(app.version);", (0.5, 1))
            if isinstance(version, str) and version:
                return True
        if monotonic() >= deadline:
            return False
        sleep(0.4)


def wait_for_exit() -> None:
    deadline = monotonic() + 20
    while premiere_pid() is not None:
        if monotonic() >= deadline:
            raise PremiereError("premiere_quit_timeout", 504, "Premiere 尚未退出，请检查是否有保存提示。")
        sleep(0.4)
