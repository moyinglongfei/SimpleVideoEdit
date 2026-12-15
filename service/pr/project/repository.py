from database.repositories.project_catalog import get_project_details as get_project_details
from database.repositories.project_catalog import list_projects as pr_list_projects
from database.repositories.project_catalog import registered_project_path as registered_project_path
from database.repositories.pr_project_revisions import changes_since as changes_since
from database.repositories.pr_project_revisions import sync_project as sync_project
from exceptions import PremiereError


def version_conflict(project_id: str, expected_version: int) -> PremiereError:
    """构造包含新版本和期间变更的版本冲突错误。"""
    details = changes_since(project_id, expected_version) or {}
    return PremiereError("version_conflict", 409, "工程版本已变化，请根据变更重新规划。", details={
        "expected_version": expected_version, **details,
    })
