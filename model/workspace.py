"""工作间请求与宿主状态模型。"""

from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


# 输入模型及共用标识

ProjectId = Annotated[str, StringConstraints(pattern=r"\S")]
ProjectType = Literal["pr", "ae"]


# `PATCH /api/workspaces/{workspace_id}` 的请求体，用于更新 PR 或 AE 的工程绑定。
class WorkspaceProject(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    pr_project_id: ProjectId | None = None
    ae_project_id: ProjectId | None = None


# `POST /api/workspaces` 的请求体，用于创建工作间并设置初始工程。
class CreateWorkspace(WorkspaceProject):
    pass


# `read_workspace` 工具的空参数模型，用于读取当前工作间。
class ReadWorkspaceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


# `import_project` 工具及接口的参数，自动识别 `.prproj` / `.aep` 并导入到 `projects/` 与数据库。
class ImportProjectArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_path: ProjectId = Field(description="要导入的已有 .prproj 或 .aep 工程文件绝对路径")
    project_name: ProjectId | None = Field(default=None, description="导入到 projects/<name>/ 下的工程名（默认沿用原文件名）")
    copy_media: bool = Field(default=False, description="是否复制引用的本地素材到 projects/<name>/media/ 并重链接（默认 false，保留原引用）")
    switch_workspace: bool = Field(default=False, description="导入完成后切换当前工作间到该工程")


# FastAPI 响应模型

# PR 和 AE 观察器共用的活动时间轴信息，也嵌在宿主状态响应中。
@dataclass(frozen=True)
class HostTimeline:
    id: str | int
    name: str
    project_path: str | None


# 描述一个宿主是否运行以及桥接是否就绪。
class HostConnection(TypedDict):
    running: bool
    bridge_ready: bool | None


# 按 PR 和 AE 汇总的两份宿主连接状态。
class HostConnections(TypedDict):
    pr: HostConnection
    ae: HostConnection


# `GET /api/workspace/host-timelines` 的响应，也是工作间服务的宿主状态结构。
class HostTimelines(TypedDict):
    pr: HostTimeline | None
    ae: HostTimeline | None
    status: HostConnections


__all__ = [
    "CreateWorkspace",
    "HostConnection",
    "HostConnections",
    "HostTimeline",
    "HostTimelines",
    "ImportProjectArgs",
    "ProjectId",
    "ProjectType",
    "ReadWorkspaceArgs",
    "WorkspaceProject",
]
