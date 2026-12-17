"""工作间请求模型。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints


ProjectId = Annotated[str, StringConstraints(pattern=r"\S")]
ProjectType = Literal["pr", "ae"]


class WorkspaceProject(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    pr_project_id: ProjectId | None = None
    ae_project_id: ProjectId | None = None


class CreateWorkspace(WorkspaceProject):
    pass


class ReadWorkspaceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


__all__ = [
    "CreateWorkspace",
    "ProjectId",
    "ProjectType",
    "ReadWorkspaceArgs",
    "WorkspaceProject",
]
