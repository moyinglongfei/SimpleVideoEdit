from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from core.script_events import script_events
from core.workspace import require_workspace_project_id
from database.connection import DatabaseError
from database.repositories import ae_effects, ae_projects, scripts
from exceptions import PremiereError
from model.script import ScriptItemPatch
from model.workspace import ProjectType
from service.pr.effect import list_effects
from service.pr.project import changes_since, get_project_details, pr_list_projects
from service.script.crud import patch_project_item


router = APIRouter()


@router.get("/api/workspace/scripts")
def current_workspace_scripts() -> dict:
    try:
        return scripts.workspace_scripts()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取工作间脚本。") from error


@router.get("/api/script-events")
async def watch_scripts() -> StreamingResponse:
    return StreamingResponse(script_events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.patch("/api/scripts/{project_type}/{project_id}/items/{script_item_id}")
def patch_script_item(project_type: ProjectType, project_id: str, script_item_id: str, patch: ScriptItemPatch) -> dict:
    try:
        return patch_project_item(project_id, script_item_id, patch, project_type=project_type)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法保存脚本条目。") from error


@router.get("/api/projects")
def projects() -> list[dict[str, Any]]:
    try:
        return pr_list_projects()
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


@router.get("/api/ae/projects/{project_id}/changes")
def ae_project_changes(project_id: str, after_version: Annotated[int, Query(ge=0)] = 0) -> dict[str, Any]:
    try:
        result = ae_projects.changes_since(project_id, after_version)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 版本变化。") from error
    if result is None:
        raise HTTPException(404, "找不到该 AE 项目。")
    return result


@router.get("/api/ae/projects")
def list_ae_projects() -> list[dict[str, Any]]:
    try:
        return ae_projects.list_projects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 项目列表。") from error


@router.get("/api/ae/projects/{project_id}")
def ae_project_details(project_id: str) -> dict[str, Any]:
    try:
        project = ae_projects.get_project(project_id)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 项目信息。") from error
    if project is None:
        raise HTTPException(404, "找不到该 AE 项目。")
    return project


@router.get("/api/ae/effects")
def list_ae_effects() -> list[dict[str, Any]]:
    try:
        return ae_effects.list_effects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 效果目录。") from error
