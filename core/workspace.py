from threading import Lock

from database.models import Workspace
from database.repositories import workspaces
from exceptions import PremiereError, WorkspaceProjectNotFound


_lock = Lock()
_current_workspace: Workspace | None = None


def get_current_workspace() -> Workspace | None:
    """供同一后端进程的其他包读取当前工作间。"""
    with _lock:
        return _current_workspace


def require_workspace_project_id(project_id: str | None = None) -> str:
    """读取当前工程，并按需核对调用原先依据的工程 ID。"""
    workspace = get_current_workspace()
    if workspace is None or workspace.project_id is None:
        raise PremiereError("workspace_project_required", 409, "请先为工作间选择一个 Premiere 工程。")
    if project_id is not None and project_id != workspace.project_id:
        raise PremiereError("workspace_project_mismatch", 409, "工作间关联的工程已变化，请重新读取工程。")
    return workspace.project_id


def create_workspace(project_id: str | None) -> Workspace:
    """提交新工作间后更新进程内的当前值。"""
    global _current_workspace
    with _lock:
        workspace = workspaces.create_workspace(project_id)
        _current_workspace = workspace
        return workspace


def update_workspace_project(workspace_id: str, project_id: str | None) -> Workspace | None:
    """提交工程关联后更新进程内的当前值。"""
    global _current_workspace
    with _lock:
        workspace = workspaces.update_workspace_project(workspace_id, project_id)
        if workspace is not None:
            _current_workspace = workspace
        return workspace


def bind_current_workspace_project(project_id: str) -> Workspace:
    """将已确认的 Premiere 工程关联到当前工作间。"""
    workspace = get_current_workspace()
    if workspace is None:
        return create_workspace(project_id)
    updated = update_workspace_project(workspace.workspace_id, project_id)
    if updated is None:
        raise WorkspaceProjectNotFound("找不到当前工作间。")
    return updated


def restore_workspace() -> None:
    """启动时从 SQLite 恢复当前工作间。"""
    global _current_workspace
    with _lock:
        _current_workspace = workspaces.get_active_workspace()
