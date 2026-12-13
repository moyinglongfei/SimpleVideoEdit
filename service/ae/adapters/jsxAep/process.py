import os
import subprocess
from contextlib import suppress
from pathlib import Path
from time import monotonic, sleep

from exceptions import AfterEffectsError
from utils.windows_process import windows_process_ids

from .connection import ping

_EXE = "AfterFX.exe"
_APP_NAME = "Adobe After Effects"


def after_effects_pid() -> int | None:
    if os.name != "nt":
        raise AfterEffectsError("ae_platform_unsupported", 501, "当前的 AE 进程控制支持 Windows。")
    try:
        pids = windows_process_ids(_EXE)
    except OSError as error:
        raise AfterEffectsError("ae_process_unavailable", 503, "无法查询 After Effects 进程。") from error
    if len(pids) > 1:
        raise AfterEffectsError("ae_multiple_processes", 409, "检测到多个 After Effects 进程，无法确定控制目标。")
    return pids[0] if pids else None


def _registered_installations() -> list[tuple[str, Path]]:
    import winreg

    installations = []
    uninstall_key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            access = winreg.KEY_READ | view
            with suppress(OSError), winreg.OpenKey(hive, uninstall_key, 0, access) as parent:
                for index in range(winreg.QueryInfoKey(parent)[0]):
                    with suppress(OSError), winreg.OpenKey(parent, winreg.EnumKey(parent, index), 0, access) as entry:
                        name = str(winreg.QueryValueEx(entry, "DisplayName")[0])
                        if not name.casefold().startswith(_APP_NAME.casefold()):
                            continue
                        folder = Path(os.path.expandvars(str(winreg.QueryValueEx(entry, "InstallLocation")[0]).strip(' "')))
                        if folder.is_absolute():
                            installations.append((name, folder))
    return sorted(installations, reverse=True)


def _start_menu_executable() -> Path | None:
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = """
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$folders = @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('CommonPrograms'))
$shell = New-Object -ComObject WScript.Shell
$shortcuts = foreach ($folder in $folders) {
    if ($folder) {
        Get-ChildItem -LiteralPath $folder -Filter 'Adobe After Effects*.lnk' -File -Recurse -ErrorAction SilentlyContinue
    }
}
foreach ($shortcut in ($shortcuts | Sort-Object Name -Descending)) {
    $shell.CreateShortcut($shortcut.FullName).TargetPath
}
"""
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, check=True, encoding="utf-8", timeout=6, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    for target in result.stdout.splitlines():
        path = Path(target)
        if path.is_absolute() and path.name.casefold() == _EXE.casefold() and path.is_file():
            return path
    return None


def _installed_after_effects(executable_path: str | None) -> Path:
    if executable_path is not None:
        path = Path(executable_path)
        if path.is_absolute() and path.name.casefold() == _EXE.casefold() and path.is_file():
            return path
        raise AfterEffectsError("ae_invalid_executable_path", 422, "请提供有效的 AfterFX.exe 绝对路径。")

    for name, location in _registered_installations():
        for folder in (location, location / "Support Files", location / name / "Support Files"):
            path = folder / _EXE
            if path.is_file():
                return path
    adobe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Adobe"
    for path in sorted(adobe.glob(f"{_APP_NAME}*/Support Files/{_EXE}"), reverse=True):
        if path.is_file():
            return path
    if (path := _start_menu_executable()) is not None:
        return path
    raise AfterEffectsError("ae_not_installed", 503, "找不到 After Effects，可传入 AfterFX.exe 的绝对路径。")


def launch_after_effects(executable_path: str | None) -> int:
    application = _installed_after_effects(executable_path)
    try:
        subprocess.Popen([str(application)], cwd=application.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=subprocess.DETACHED_PROCESS)
    except (OSError, ValueError) as error:
        raise AfterEffectsError("ae_start_failed", 503, "无法启动 After Effects。") from error
    deadline = monotonic() + 12
    while True:
        if (pid := after_effects_pid()) is not None:
            return pid
        if monotonic() >= deadline:
            raise AfterEffectsError("ae_start_timeout", 504, "等待 After Effects 进程启动超时。")
        sleep(0.4)


def wait_for_bridge(pid: int, seconds: float) -> bool:
    deadline = monotonic() + seconds
    while after_effects_pid() == pid:
        if ping(timeout=1):
            return True
        if monotonic() >= deadline:
            return False
        sleep(0.4)
    raise AfterEffectsError("ae_start_failed", 503, "After Effects 在初始化期间退出或更换了进程。")


def wait_for_exit(pid: int) -> None:
    deadline = monotonic() + 20
    while (running_pid := after_effects_pid()) is not None:
        if running_pid != pid:
            raise AfterEffectsError("ae_process_changed", 409, "原 After Effects 已退出，检测到另一个 AE 进程正在运行。")
        if monotonic() >= deadline:
            raise AfterEffectsError("ae_quit_timeout", 504, "After Effects 尚未退出，请检查应用中的提示。")
        sleep(0.4)
