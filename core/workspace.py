from threading import Lock

from database.models import Workspace
from database.repositories import workspaces
from exceptions import AfterEffectsError, PremiereError, WorkspaceProjectNotFound
from model.workspace import ProjectType, WorkspaceProject

from .script_events import notify_scripts_changed


_lock = Lock()
_current_workspace: Workspace | None = None


def get_current_workspace() -> Workspace | None:
    """供同一后端进程的其他包读取当前工作间。"""
    with _lock:
        return _current_workspace


def require_workspace_project_id(project_id: str | None = None, *, project_type: ProjectType = "pr") -> str:
    """读取当前工程，并按需核对调用原先依据的工程 ID。"""
    workspace = get_current_workspace()
    current = getattr(workspace, f"{project_type}_project_id", None)
    error = PremiereError if project_type == "pr" else AfterEffectsError
    host = "Premiere" if project_type == "pr" else "After Effects"
    if current is None:
        raise error("workspace_project_required", 409, f"请先为工作间选择一个 {host} 工程。")
    if project_id is not None and project_id != current:
        raise error("workspace_project_mismatch", 409, f"工作间关联的 {host} 工程已变化，请重新读取工程。")
    return current


def create_workspace(pr_project_id: str | None = None, ae_project_id: str | None = None) -> Workspace:
    """提交新工作间后更新进程内的当前值。"""
    global _current_workspace
    with _lock:
        workspace = workspaces.create_workspace(pr_project_id, ae_project_id)
        _current_workspace = workspace
    notify_scripts_changed()
    return workspace


def update_workspace_projects(workspace_id: str, projects: WorkspaceProject) -> Workspace | None:
    """提交工程关联后更新进程内的当前值。"""
    global _current_workspace
    with _lock:
        workspace = workspaces.update_workspace_projects(workspace_id, projects)
        if workspace is not None:
            _current_workspace = workspace
    if workspace is not None:
        notify_scripts_changed()
    return workspace


def bind_current_workspace_project(project_id: str, *, project_type: ProjectType = "pr") -> Workspace:
    """将已确认的工程关联到当前工作间对应的 PR 或 AE 字段。"""
    global _current_workspace
    projects = WorkspaceProject(**{f"{project_type}_project_id": project_id})
    with _lock:
        if _current_workspace is None:
            _current_workspace = workspaces.create_workspace(projects.pr_project_id, projects.ae_project_id)
        else:
            updated = workspaces.update_workspace_projects(_current_workspace.workspace_id, projects)
            if updated is None:
                raise WorkspaceProjectNotFound("找不到当前工作间。")
            _current_workspace = updated
        workspace = _current_workspace
    notify_scripts_changed()
    return workspace


def restore_workspace() -> None:
    """启动时从 SQLite 恢复当前工作间。"""
    global _current_workspace
    with _lock:
        _current_workspace = workspaces.get_active_workspace()
    notify_scripts_changed()
