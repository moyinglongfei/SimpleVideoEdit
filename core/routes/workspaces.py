from uuid import UUID

from fastapi import APIRouter, HTTPException

from core.operations import operation_queue
from database.connection import DatabaseError
from database.models import Workspace
from exceptions import PremiereError, WorkspaceProjectNotFound
from model.workspace import CreateWorkspace, HostTimelines, WorkspaceProject
from service.workspace import create_workspace, get_current_workspace, get_host_state, list_workspaces, update_workspace_projects


router = APIRouter()


@router.get("/api/workspace")
def current_workspace() -> Workspace | None:
    return get_current_workspace()


@router.get("/api/workspace/host-timelines")
async def host_timelines() -> HostTimelines:
    return get_host_state()


@router.get("/api/workspaces")
def workspaces() -> list[Workspace]:
    try:
        return list_workspaces()
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法读取工作间。") from error


@router.post("/api/workspaces", status_code=201)
async def open_workspace(request: CreateWorkspace) -> Workspace:
    try:
        return await operation_queue.submit(
            "create_workspace", lambda: create_workspace(request.pr_project_id, request.ae_project_id), source="workspace",
        ).wait()
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error
    except WorkspaceProjectNotFound as error:
        raise HTTPException(404, str(error)) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法创建工作间。") from error


@router.patch("/api/workspaces/{workspace_id}")
async def bind_workspace_project(workspace_id: UUID, request: WorkspaceProject) -> Workspace:
    try:
        workspace = await operation_queue.submit(
            "bind_workspace_project", lambda: update_workspace_projects(str(workspace_id), request),
            source="workspace",
        ).wait()
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error)}) from error
    except WorkspaceProjectNotFound as error:
        raise HTTPException(404, str(error)) from error
    except (OSError, DatabaseError) as error:
        raise HTTPException(503, "暂时无法更新工作间。") from error
    if workspace is None:
        raise HTTPException(404, "找不到该工作间。")
    return workspace
