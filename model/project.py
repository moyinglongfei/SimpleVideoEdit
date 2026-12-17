from typing import TypedDict

from pydantic import JsonValue

from .clip import Clip
from .composition import Composition
from .operation import OperationRecord
from .pr_element import PremiereElement, ProjectElement
from .script import Script
from .sequence import Sequence


# FastAPI 响应模型

# PR、AE 工程列表和详情共用的工程 ID、时间和编辑版本。
class ProjectMetadata(TypedDict):
    project_id: str
    created_at: str | None
    edited_at: str | None
    saved_at: str | None
    edit_version: int


# PR 工程详情 `project` 中的工程信息，也供 PR 工程列表复用。
class PremiereProject(ProjectMetadata):
    name: str
    path: str
    script_id: str | None


# `GET /api/projects` 返回的单个 PR 工程，包含素材和序列数量。
class PremiereSummary(PremiereProject):
    element_count: int
    sequence_count: int


# PR 工程详情中的素材箱记录，使用父 ID 表达层级。
class ProjectBin(TypedDict):
    bin_id: str
    parent_bin_id: str | None
    name: str


# 按 ID 读取 PR 工程和读取当前 PR 工程时共用的详情响应。
class PremiereDetails(TypedDict):
    project: PremiereProject
    scripts: list[Script]
    sequences: list[Sequence]
    bins: list[ProjectBin]
    elements: list[PremiereElement]
    clips: list[Clip]
    operations: list[OperationRecord]


# `GET /api/ae/projects` 返回的单个 AE 工程，包含合成和素材数量。
class AfterEffectsSummary(ProjectMetadata):
    project_name: str
    project_path: str
    element_count: int
    composition_count: int


# AE 工程详情中的文件夹记录，使用父 ID 表达层级。
class ProjectFolder(TypedDict):
    folder_id: int
    parent_folder_id: int | None
    name: str


# `GET /api/ae/projects/{project_id}` 的响应，包含工程快照、合成、素材和脚本。
class AfterEffectsDetails(ProjectMetadata):
    project_name: str | None
    project_path: str | None
    script_id: str | None
    script: Script | None
    revision: int
    active_comp_id: int | None
    bits_per_channel: int
    dirty: bool | None
    item_count: int
    scripts: list[Script]
    compositions: list[Composition]
    folders: list[ProjectFolder]
    elements: list[ProjectElement]
    media_paths: list[str]
    media_folder_ids: dict[str, list[int]]


# 一次工程版本变化中的单个字段差异，记录字段路径及前后值。
class FieldChange(TypedDict):
    path: list[str]
    before: JsonValue
    after: JsonValue


# PR、AE 版本变化接口及批量任务结果共用的单次工程修订。
class ProjectRevision(TypedDict):
    edit_version: int
    base_version: int
    action: str
    source: str
    created_at: str
    changes: list[FieldChange]


# PR 和 AE 工程版本变化接口共用的响应，包含当前版本及所查版本之后的修订。
class ProjectChanges(TypedDict):
    project_id: str
    current_version: int
    changes: list[ProjectRevision]
