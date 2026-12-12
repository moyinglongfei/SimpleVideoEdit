"""工作间请求模型。"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


ProjectId = Annotated[str, StringConstraints(pattern=r"\S")]


class WorkspaceProject(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_id: ProjectId | None


class CreateWorkspace(WorkspaceProject):
    project_id: ProjectId | None = None

__all__ = [
    "CreateWorkspace",
    "ProjectId",
    "WorkspaceProject",
]
