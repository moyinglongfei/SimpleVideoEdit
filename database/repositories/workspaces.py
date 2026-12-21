import sqlite3
from os.path import normcase
from pathlib import Path
from uuid import uuid4

from exceptions import AfterEffectsError, PremiereError, WorkspaceProjectNotFound
from model.workspace import HostTimeline, ProjectType, WorkspaceProject

from ..connection import read_connection, write_connection
from ..models import Workspace, utc_timestamp


def _record(row: sqlite3.Row) -> Workspace:
    return Workspace(**{**row, "is_current": bool(row["is_current"])})


def _check_project(connection: sqlite3.Connection, project_id: str | None, project_type: ProjectType) -> None:
    if project_id is None:
        return
    project = connection.execute(f"SELECT 1 FROM {project_type}_project WHERE project_id=?", (project_id,)).fetchone()
    if project is None:
        host = "Premiere" if project_type == "pr" else "After Effects"
        raise WorkspaceProjectNotFound(f"找不到该 {host} 工程。")


def require_current_project(connection: sqlite3.Connection, project_id: str, *, project_type: ProjectType = "pr") -> None:
    row = connection.execute(f"SELECT {project_type}_project_id FROM workspaces WHERE is_current=1").fetchone()
    if row is None or row[0] != project_id:
        error = PremiereError if project_type == "pr" else AfterEffectsError
        raise error("workspace_project_mismatch", 409, "工作间关联的工程已变化，请重新提交。")


def get_active_workspace() -> Workspace | None:
    """读取上次选中的工作间。"""
    with read_connection() as connection:
        row = connection.execute("SELECT * FROM workspaces WHERE is_current=1").fetchone()
        return _record(row) if row else None


def list_workspaces() -> list[Workspace]:
    """按当前状态及更新时间列出工作间。"""
    with read_connection() as connection:
        return [_record(row) for row in connection.execute(
            "SELECT * FROM workspaces ORDER BY is_current DESC, updated_at DESC, workspace_id",
        )]


def create_workspace(pr_project_id: str | None = None, ae_project_id: str | None = None) -> Workspace:
    """新建工作间并切换为当前工作间。"""
    with write_connection("workspace") as connection:
        _check_project(connection, pr_project_id, "pr")
        _check_project(connection, ae_project_id, "ae")
        now = utc_timestamp()
        workspace_id = str(uuid4())
        connection.execute("UPDATE workspaces SET is_current=0 WHERE is_current=1")
        connection.execute(
            "INSERT INTO workspaces (workspace_id, pr_project_id, ae_project_id, created_at, updated_at, is_current) VALUES (?, ?, ?, ?, ?, 1)",
            (workspace_id, pr_project_id, ae_project_id, now, now),
        )
        return Workspace(workspace_id, pr_project_id, ae_project_id, now, now, True)


def update_workspace_projects(workspace_id: str, projects: WorkspaceProject) -> Workspace | None:
    """更新工程关联并切换到这个工作间。"""
    with write_connection("workspace") as connection:
        row = connection.execute("SELECT * FROM workspaces WHERE workspace_id=?", (workspace_id,)).fetchone()
        if row is None:
            return None
        changes = projects.model_dump(exclude_unset=True)
        pr_project_id = changes.get("pr_project_id", row["pr_project_id"])
        ae_project_id = changes.get("ae_project_id", row["ae_project_id"])
        _check_project(connection, pr_project_id, "pr")
        _check_project(connection, ae_project_id, "ae")
        now = utc_timestamp()
        connection.execute("UPDATE workspaces SET is_current=0 WHERE is_current=1")
        return _record(connection.execute("""
            UPDATE workspaces SET
                pr_sequence_id=CASE WHEN pr_project_id IS ? THEN pr_sequence_id END,
                ae_comp_id=CASE WHEN ae_project_id IS ? THEN ae_comp_id END,
                pr_project_id=?, ae_project_id=?, updated_at=?, is_current=1
            WHERE workspace_id=? RETURNING *
        """, (pr_project_id, ae_project_id, pr_project_id, ae_project_id, now, workspace_id)).fetchone())


def sync_host_timeline(host: ProjectType, timeline: HostTimeline | None) -> None:
    column = "pr_sequence_id" if host == "pr" else "ae_comp_id"
    path = str(Path(timeline.project_path).resolve()) if timeline and timeline.project_path else None
    path_match = "path COLLATE NOCASE" if host == "pr" else "path_key"
    target = f"""CASE WHEN {host}_project_id IN (
        SELECT project_id FROM {host}_project WHERE {path_match} = ?
    ) THEN ? END"""
    values = (normcase(path) if path and host == "ae" else path, timeline.id if timeline else None)
    with read_connection() as connection:
        if connection.execute(f"SELECT 1 FROM workspaces WHERE {column} IS NOT ({target}) LIMIT 1", values).fetchone() is None:
            return
    with write_connection("workspace") as connection:
        connection.execute(f"""
            UPDATE workspaces SET {column}=({target}), updated_at=?
            WHERE {column} IS NOT ({target})
        """, (*values, utc_timestamp(), *values))
