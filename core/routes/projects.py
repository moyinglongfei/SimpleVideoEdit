from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from core.workspace import require_workspace_project_id
from database.connection import DatabaseError
from exceptions import PremiereError
from service.effect import list_effects
from service.project import changes_since, get_project_details, list_projects


router = APIRouter()


@router.get("/api/projects")
def projects() -> list[dict[str, Any]]:
    try:
        return list_projects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取项目列表。") from error


@router.get("/api/effects")
def effects() -> list[dict[str, str]]:
    try:
        return list_effects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取效果目录。") from error


@router.get("/api/projects/{project_id}")
def project_details(project_id: str) -> dict[str, Any]:
    try:
        project = get_project_details(project_id)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取项目信息。") from error
    if project is None:
        raise HTTPException(404, "找不到该项目。")
    return project


def _current_project_id() -> str:
    try:
        return require_workspace_project_id()
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error


@router.get("/api/project")
def current_project_details() -> dict[str, Any]:
    return project_details(_current_project_id())


@router.get("/api/projects/{project_id}/changes")
def project_changes(project_id: str, after_version: Annotated[int, Query(ge=0)] = 0) -> dict[str, Any]:
    try:
        result = changes_since(project_id, after_version)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取版本变化。") from error
    if result is None:
        raise HTTPException(404, "找不到该项目。")
    return result


@router.get("/api/project/changes")
def current_project_changes(after_version: Annotated[int, Query(ge=0)] = 0) -> dict[str, Any]:
    return project_changes(_current_project_id(), after_version)
