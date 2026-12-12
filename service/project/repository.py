from pathlib import Path

from database.repositories.project_catalog import get_project_details as get_project_details
from database.repositories.project_catalog import get_project_path
from database.repositories.project_catalog import list_projects as list_projects
from database.repositories.project_revisions import changes_since as changes_since
from database.repositories.project_revisions import sync_project as sync_project
from exceptions import PremiereError
from exceptions.premiere_tools import SWITCH_PROJECT_FAILURES


def registered_project_path(project_id: str) -> Path:
    """查找已登记工程的路径。"""
    path = get_project_path(project_id)
    if path is None:
        raise PremiereError("project_not_found", *SWITCH_PROJECT_FAILURES["project_not_found"])
    return Path(path).resolve()


def version_conflict(project_id: str, expected_version: int) -> PremiereError:
    """构造包含新版本和期间变更的版本冲突错误。"""
    details = changes_since(project_id, expected_version) or {}
    return PremiereError("version_conflict", 409, "工程版本已变化，请根据变更重新规划。", details={
        "expected_version": expected_version, **details,
    })
