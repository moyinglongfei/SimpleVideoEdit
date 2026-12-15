from exceptions import AfterEffectsError
from model.ae_project import AfterEffectsAppArgs, AeReadProjectArgs, StartAfterEffectsArgs

from ..adapters.jsxAep.process import after_effects_pid, launch_after_effects, wait_for_bridge, wait_for_exit
from .crud import _call, ae_close_project
from .observer import observer


def ae_start_app(args: StartAfterEffectsArgs) -> dict:
    """启动 AE，并分别报告进程和 AE Link 的状态。"""
    pid = after_effects_pid()
    already_running = pid is not None
    if pid is None:
        pid = launch_after_effects(args.executable_path)
    ready = wait_for_bridge(pid, 2 if already_running else 10)
    if after_effects_pid() != pid:
        raise AfterEffectsError("ae_process_changed", 409, "After Effects 在初始化期间退出或更换了进程。")
    observer.set_pid(pid)
    return {"running": True, "pid": pid, "bridge_ready": ready, "already_running": already_running}


def ae_quit_app(_: AfterEffectsAppArgs) -> dict:
    """保存并关闭当前工程，再发出正常退出指令并确认进程已退出。"""
    pid = after_effects_pid()
    if pid is None:
        observer.set_pid(None)
        return {"running": False, "exited": True, "already_stopped": True}
    project = ae_close_project(AeReadProjectArgs())
    if after_effects_pid() != pid:
        raise AfterEffectsError("ae_process_changed", 409, "保存后 After Effects 进程已变化，请核对当前应用状态。")
    try:
        _call("quit_app", {}, timeout=8)
    except AfterEffectsError as error:
        if error.code not in {"ae_bridge_unavailable", "ae_bridge_timeout"}:
            raise
        # AE 退出时可能先断开面板，再结束进程。
    wait_for_exit(pid)
    observer.set_pid(None)
    return {"running": False, "exited": True, "already_stopped": False, **project}
