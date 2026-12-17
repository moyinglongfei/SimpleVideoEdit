from pathlib import Path
from uuid import uuid4

from database.connection import DatabaseError
from exceptions import PremiereError
from exceptions.premiere_tools import PREMIERE_LIFECYCLE_FAILURES, SWITCH_PROJECT_FAILURES
from model.pr_project import OpenProjectArgs, PremiereAppArgs, ProjectArgs, PrReadProjectArgs, RestartPremiereArgs
from service.pr.adapters.index import backend_scope
from service.pr.adapters.pymiere.connection import evaluate
from service.pr.adapters.pymiere.premiere import LIFECYCLE_SCRIPT
from service.pr.adapters.pymiere.process import launch_premiere, premiere_pid, wait_for_bridge, wait_for_exit
from tools.runtime.operation_log import record_project_path

from .crud import PROJECTS_DIR, pr_activate_project, pr_read_project
from .observer import observer
from .repository import changes_since, registered_project_path, sync_project


def _start(*, attach_existing: bool = True) -> dict:
    pid = premiere_pid()
    already_running = pid is not None
    if pid is None:
        pid = launch_premiere()
    ready = wait_for_bridge(4 if already_running else 25)
    if premiere_pid() != pid:
        raise PremiereError("premiere_start_failed", 503, "Premiere 在初始化期间退出或更换了进程。")
    if attach_existing or not already_running:
        observer.set_pid(pid)
    return {"running": True, "pid": pid, "bridge_ready": ready, "already_running": already_running}


def pr_start_app(_: PremiereAppArgs) -> dict:
    return _start()


def _activate(path: Path, project_id: str | None) -> dict:
    with backend_scope(selected="pymiere"):
        return pr_activate_project(path, project_id)


def pr_open_project(args: OpenProjectArgs) -> dict:
    """打开或激活工程，并读取可供编辑的实时上下文。"""
    from service.workspace import require_workspace_project_id

    project_id = args.project_id
    if args.project_path is None:
        project_id = project_id or require_workspace_project_id()
        path = registered_project_path(project_id)
    else:
        try:
            path = Path(args.project_path)
            if not path.is_absolute():
                raise ValueError("expected an absolute path")
            path = path.resolve()
        except (OSError, ValueError, RuntimeError) as error:
            raise PremiereError("invalid_project_path", *SWITCH_PROJECT_FAILURES["invalid_project_path"]) from error
    if path.suffix.lower() != ".prproj":
        raise PremiereError("invalid_project_path", *SWITCH_PROJECT_FAILURES["invalid_project_path"])
    if not path.is_file():
        raise PremiereError("project_not_found", *SWITCH_PROJECT_FAILURES["project_not_found"])
    if not _start(attach_existing=False)["bridge_ready"]:
        raise PremiereError("bridge_unavailable", 503, "Premiere 已启动，请打开 Pymiere Link 后重试打开工程。")
    target = _activate(path, project_id)
    with backend_scope(selected="pymiere"):
        result = pr_read_project(PrReadProjectArgs(project_id=target["project_id"], project_path=target["project_path"]))
    return {**result, "opened": True}


def _lifecycle(operation: str, result_key: str, timeout: float, **arguments) -> dict:
    return evaluate(LIFECYCLE_SCRIPT, {"operation": operation, **arguments}, result_key, PREMIERE_LIFECYCLE_FAILURES,
                    timeout=(1, timeout))


def _sync_saved(project: dict, snapshot: dict | None) -> None:
    if (not isinstance(snapshot, dict) or snapshot.get("project_id") != project["project_id"]
            or not isinstance(snapshot.get("sequences"), dict) or not snapshot.get("project_path")):
        project["catalog_error"] = "project_snapshot_unavailable"
        return
    try:
        project["edit_version"] = sync_project(snapshot, saved=True, record_unchanged=False)
    except (DatabaseError, OSError, PremiereError):
        project["catalog_error"] = "project_catalog_write_failed"


def pr_close_project(args: ProjectArgs) -> dict:
    """先保存再关闭工作间的工程，并保留工作间关联。"""
    from service.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(args.project_id)
    path = registered_project_path(project_id)
    record_project_path(path)
    result = {"project_id": project_id, "project_path": str(path), "closed": True, "already_closed": True}
    if premiere_pid() is not None:
        result.update(_lifecycle("close", "closed", 20, project_id=project_id, project_path=str(path)))
        if result.get("saved"):
            result["already_closed"] = False
            _sync_saved(result, result.pop("snapshot", None))
    if "edit_version" not in result:
        revisions = changes_since(project_id, 0)
        if revisions is not None:
            result["edit_version"] = revisions["current_version"]
    return result


def _quit() -> dict:
    pid = premiere_pid()
    if pid is None:
        observer.set_pid(None)
        return {"running": False, "exited": True, "already_stopped": True, "saved_projects": []}

    prepared = _lifecycle("save_all", "saved_projects", 25, recovery_root=str(PROJECTS_DIR), recovery_token=uuid4().hex[:12])
    records = prepared["saved_projects"]
    if not isinstance(records, dict):
        raise PremiereError("premiere_lifecycle_failed", 502, "Premiere 未返回可核对的工程保存记录。")
    projects = list(records.values())
    active = next((item for item in projects if item["project_id"] == prepared.get("active_project_id")), None)
    if active is not None:
        record_project_path(Path(active["project_path"]))
    for project in projects:
        _sync_saved(project, project.pop("snapshot", None))
        project.pop("edit_version", None)

    if premiere_pid() != pid:
        raise PremiereError("premiere_process_changed", 409, "保存后 Premiere 进程已变化，请重新提交退出或重启。")
    try:
        _lifecycle("quit", "quit_requested", 25, project_count=len(projects),
                   expected_projects={item["project_id"]: item["project_path"] for item in projects})
    except PremiereError as error:
        if error.code not in {"bridge_unavailable", "edit_failed"}:
            raise
        # 退出时连接可能先于响应断开，最终以进程状态为准。
    wait_for_exit()
    observer.set_pid(None)
    return {"running": False, "exited": True, "already_stopped": False,
            "saved_projects": projects, "previous_active_project": active}


def pr_quit_app(_: PremiereAppArgs) -> dict:
    return _quit()


def restart_app(args: RestartPremiereArgs) -> dict:
    """保存工程并正常退出，等旧进程停止后再启动。"""
    before = _quit()
    try:
        started = _start()
    except PremiereError as error:
        raise PremiereError(error.code, error.status, str(error), details={
            **error.details, "exited": before["exited"], "saved_projects": before["saved_projects"],
        }) from error
    result = {"saved_projects": before["saved_projects"], **started, "restarted": True}
    previous = before.get("previous_active_project")
    if args.reopen_project and previous is not None:
        try:
            if not started["bridge_ready"]:
                raise PremiereError("bridge_unavailable", 503, "Premiere 已启动，请打开 Pymiere Link 后重新打开工程。")
            result["restored_project"] = _activate(Path(previous["project_path"]), previous["project_id"])
        except PremiereError as error:
            result["restore_error"] = {"code": error.code, "message": str(error)}
    return result
