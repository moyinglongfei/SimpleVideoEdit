from typing import Annotated, Literal

from fastapi import APIRouter, Body, HTTPException, Query
from fastapi.responses import StreamingResponse

from core.resource_events import resource_events
from database.connection import DatabaseError
from database.repositories import ae_effects, ae_projects, scene_layouts
from exceptions import AfterEffectsError, PremiereError
from model.ae_effect import AfterEffectsEffect
from model.layout import SaveSceneLayoutArgs, ScriptItemLayout
from model.pr_effect import PremiereEffect
from model.project import AfterEffectsDetails, AfterEffectsSummary, PremiereDetails, PremiereSummary, ProjectChanges
from model.script import EditedScript, Script, ScriptDraft, ScriptItemDraft, ScriptItemPatch, WorkspaceScripts
from model.workspace import ImportProjectArgs, ProjectType
from service.pr.effect import list_effects
from service.pr.project import changes_since, get_project_details, pr_list_projects
from service.script.crud import append_project_item, create_project_script, patch_project_item
from service.workspace import get_workspace_scripts, import_project as import_workspace_project, require_workspace_project_id


router = APIRouter()


@router.get("/api/workspace/scripts")
def current_workspace_scripts() -> WorkspaceScripts:
    try:
        return get_workspace_scripts()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取工作间脚本。") from error


@router.get("/api/events", response_class=StreamingResponse, responses={
    200: {"content": {"text/event-stream": {"schema": {"type": "string"}}},
          "description": "SSE 流。resources 事件的 data 是 JSON 字符串数组，注释帧用于保活。"},
})
async def watch_resources() -> StreamingResponse:
    return StreamingResponse(resource_events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.patch("/api/scripts/{project_type}/{project_id}/items/{script_item_id}")
def patch_script_item(project_type: ProjectType, project_id: str, script_item_id: str, patch: ScriptItemPatch) -> EditedScript:
    try:
        return patch_project_item(project_id, script_item_id, patch, project_type=project_type)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法保存脚本条目。") from error


@router.post("/api/scripts/{project_type}/{project_id}", status_code=201)
def create_script(project_type: ProjectType, project_id: str, draft: ScriptDraft) -> Script:
    try:
        return create_project_script(project_id, draft, project_type=project_type)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法创建脚本。") from error


@router.post("/api/scripts/{project_type}/{project_id}/chapters/{chapter_id}/items", status_code=201)
def add_script_item(project_type: ProjectType, project_id: str, chapter_id: str, draft: ScriptItemDraft) -> EditedScript:
    try:
        return append_project_item(project_id, chapter_id, draft, project_type=project_type)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法添加脚本条目。") from error


@router.get("/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout")
def script_item_layout(project_type: ProjectType, project_id: str, script_item_id: str) -> ScriptItemLayout:
    try:
        return scene_layouts.get_item_layout(project_type, project_id, script_item_id)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法读取画面布局。") from error


@router.put("/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout")
def save_script_item_layout(
    project_type: ProjectType, project_id: str, script_item_id: str, layout: SaveSceneLayoutArgs,
) -> ScriptItemLayout:
    try:
        return scene_layouts.save_item_layout(project_type, project_id, script_item_id, layout)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法保存画面布局。") from error


@router.post("/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout/{action}")
def restore_script_item_layout(
    project_type: ProjectType, project_id: str, script_item_id: str,
    action: Literal["undo", "redo"], revision: Annotated[str, Body(embed=True)],
) -> ScriptItemLayout:
    try:
        return scene_layouts.restore_item_layout(project_type, project_id, script_item_id, revision, action)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法恢复画面布局。") from error


@router.get("/api/projects")
def projects() -> list[PremiereSummary]:
    try:
        return pr_list_projects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取项目列表。") from error


@router.get("/api/effects")
def effects() -> list[PremiereEffect]:
    try:
        return list_effects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取效果目录。") from error


@router.get("/api/projects/{project_id}", response_model=None, responses={200: {"model": PremiereDetails}})
def project_details(project_id: str) -> PremiereDetails:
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


@router.get("/api/project", response_model=None, responses={200: {"model": PremiereDetails}})
def current_project_details() -> PremiereDetails:
    return project_details(_current_project_id())


@router.get("/api/projects/{project_id}/changes")
def project_changes(project_id: str, after_version: Annotated[int, Query(ge=0)] = 0) -> ProjectChanges:
    try:
        result = changes_since(project_id, after_version)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取版本变化。") from error
    if result is None:
        raise HTTPException(404, "找不到该项目。")
    return result


@router.get("/api/project/changes")
def current_project_changes(after_version: Annotated[int, Query(ge=0)] = 0) -> ProjectChanges:
    return project_changes(_current_project_id(), after_version)


@router.get("/api/ae/projects/{project_id}/changes")
def ae_project_changes(project_id: str, after_version: Annotated[int, Query(ge=0)] = 0) -> ProjectChanges:
    try:
        result = ae_projects.changes_since(project_id, after_version)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 版本变化。") from error
    if result is None:
        raise HTTPException(404, "找不到该 AE 项目。")
    return result


@router.get("/api/ae/projects")
def list_ae_projects() -> list[AfterEffectsSummary]:
    try:
        return ae_projects.list_projects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 项目列表。") from error


@router.get("/api/ae/projects/{project_id}", response_model=None, responses={200: {"model": AfterEffectsDetails}})
def ae_project_details(project_id: str) -> AfterEffectsDetails:
    try:
        project = ae_projects.get_project(project_id)
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 项目信息。") from error
    if project is None:
        raise HTTPException(404, "找不到该 AE 项目。")
    return project


@router.get("/api/ae/effects")
def list_ae_effects() -> list[AfterEffectsEffect]:
    try:
        return ae_effects.list_effects()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取 AE 效果目录。") from error


@router.post("/api/projects/import", status_code=201)
def import_existing_project(body: ImportProjectArgs) -> dict:
    try:
        return import_workspace_project(body)
    except (PremiereError, AfterEffectsError) as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "导入工程失败。") from error
