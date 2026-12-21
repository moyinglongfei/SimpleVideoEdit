from dataclasses import asdict
from threading import Lock

from database.models import Workspace
from database.repositories import preferences, scripts, workspaces
from exceptions import AfterEffectsError, PremiereError, WorkspaceProjectNotFound
from model.workspace import HostTimelines, ProjectType, WorkspaceProject


_lock = Lock()


def get_current_workspace() -> Workspace | None:
    return workspaces.get_active_workspace()


def list_workspaces() -> list[Workspace]:
    return workspaces.list_workspaces()


def get_workspace_scripts() -> dict:
    return scripts.workspace_scripts()


def get_host_state() -> HostTimelines:
    from service.ae.project.observer import observer as ae_observer
    from service.pr.project.observer import observer as pr_observer

    return {
        "pr": pr_observer.timeline,
        "ae": ae_observer.timeline,
        "status": {"pr": pr_observer.status(), "ae": ae_observer.status()},
    }


def read_workspace() -> dict:
    workspace = get_current_workspace()
    return {"workspace": asdict(workspace) if workspace else None, "preference": preferences.get_current_preference(), "hosts": get_host_state()}


def require_workspace_project_type(project_id: str) -> ProjectType:
    """通过工作间绑定的工程 ID 确定工程类型。"""
    workspace = get_current_workspace()
    if workspace is None or project_id not in (workspace.pr_project_id, workspace.ae_project_id):
        raise PremiereError("workspace_project_mismatch", 409, "请选择当前工作间绑定的 PR 或 AE 工程 ID。")
    if project_id == workspace.pr_project_id == workspace.ae_project_id:
        raise PremiereError("workspace_project_ambiguous", 409, "工作间的 PR 和 AE 工程使用了相同的 ID，无法确定目标。")
    return "pr" if project_id == workspace.pr_project_id else "ae"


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
    with _lock:
        return workspaces.create_workspace(pr_project_id, ae_project_id)


def update_workspace_projects(workspace_id: str, projects: WorkspaceProject) -> Workspace | None:
    with _lock:
        return workspaces.update_workspace_projects(workspace_id, projects)


def bind_current_workspace_project(project_id: str, *, project_type: ProjectType = "pr") -> Workspace:
    """将已确认的工程关联到当前工作间对应的 PR 或 AE 字段。"""
    projects = WorkspaceProject(**{f"{project_type}_project_id": project_id})
    with _lock:
        current = workspaces.get_active_workspace()
        if current is None:
            return workspaces.create_workspace(projects.pr_project_id, projects.ae_project_id)
        updated = workspaces.update_workspace_projects(current.workspace_id, projects)
        if updated is None:
            raise WorkspaceProjectNotFound("找不到当前工作间。")
        return updated
