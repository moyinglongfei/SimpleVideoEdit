from typing import Annotated, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .ae_project import CompId
from .layout import LayoutIdReference, LayoutReference, SceneLayoutView
from .pr_project import ProjectArgs
from .workspace import ProjectType

# 输入模型

RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TimelineId = RequiredText | CompId


class ScriptPlacementArgs(BaseModel):
    script_item_id: RequiredText | None = Field(
        default=None, description="脚本条目 ID。传入时按条目的放置起点和持续时长调用，覆盖 placement_seconds 和 duration_seconds。",
    )

    @model_validator(mode="after")
    def resolve_layout_reference(self) -> "ScriptPlacementArgs":
        layout = getattr(self, "layout", None)
        if isinstance(layout, LayoutIdReference):
            if self.script_item_id is None:
                raise ValueError("仅指定 layout_id 时，请提供顶层 script_item_id。")
            self.layout = LayoutReference(script_item_id=self.script_item_id, layout_id=layout.layout_id)
        return self


# 创建脚本时提交的单个条目，描述内容、时长和可选的布局引用。
class ScriptItemDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(pattern=r"\S", description="本段要展示的文字或制作说明。间隔也要写明用途。")
    type: RequiredText = Field(description="自定义条目类型，例如展示图片、展示视频、间隔或快速字幕。")
    duration_seconds: float | None = Field(
        default=None, gt=0, allow_inf_nan=False,
        description="持续秒数，例如 2.5。快速字幕可省略，由程序计算。其他类型（包括间隔）必须明确给出。",
    )
    timeline_id: TimelineId | None = Field(default=None, description="此条目的 PR 序列 ID 或 AE 合成 ID。省略时使用脚本默认值或根据布局、工程时间轴推断。")
    scene_layout_id: RequiredText | None = Field(default=None, description="该条目关联的画面布局 ID。")


# 创建脚本时提交的单个章节及其条目顺序。
class ChapterDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: RequiredText = Field(description="章节名称。")
    items: list[ScriptItemDraft] = Field(
        min_length=1, description="按时间顺序列出本章条目。停顿和留白写成独立的间隔条目。",
    )


# 创建脚本时提交的名称、默认时间轴和章节列表。
class ScriptDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: RequiredText = Field(description="脚本名称。")
    timeline_id: TimelineId | None = Field(default=None, description="本次创建采用的默认 PR 序列 ID 或 AE 合成 ID，各条目可单独指定。")
    chapters: list[ChapterDraft] = Field(
        min_length=1, description="按时间顺序列出章节。所有条目的时间从 0 秒累加，进入下一章时继续累加。",
    )


# `create_script` 的参数，在脚本草稿上补充所属工程。
class CreateScriptArgs(ScriptDraft, ProjectArgs):
    project_id: RequiredText = Field(description="当前工作间绑定的工程 ID，支持 PR 或 AE。")


# 脚本条目 PATCH 接口和编辑工具共用的更新字段。
class ScriptItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str | None = Field(default=None, pattern=r"\S", description="新的文字或制作说明。")
    type: RequiredText | None = Field(default=None, description="新的条目类型。")
    timeline_id: TimelineId | None = Field(default=None, description="关联的 PR 序列 ID 或 AE 合成 ID。显式传 null 恢复自动选择。")
    scene_layout_id: RequiredText | None = Field(default=None, description="关联的画面布局 ID。显式传 null 解除关联。")
    duration_seconds: float | None = Field(
        default=None, gt=0, allow_inf_nan=False, description="新的持续秒数。省略时沿用当前时长。",
    )

    @model_validator(mode="after")
    def require_change(self) -> "ScriptItemPatch":
        if not (self.model_fields_set & {"scene_layout_id", "timeline_id"}) and all(
            value is None for value in (self.text, self.type, self.duration_seconds)
        ):
            raise ValueError("请至少修改内容、类型、时间轴、画面布局或时长中的一项。")
        return self


# `edit_script_item` 的参数，在更新字段上补充工程和条目 ID。
class EditScriptItemArgs(ProjectArgs, ScriptItemPatch):
    project_id: RequiredText = Field(description="条目所属的工程 ID，支持当前工作间绑定的 PR 或 AE 工程。")
    script_item_id: str = Field(pattern=r"\S", description="建脚本或读取工程返回的脚本条目 ID。")


# `read_script_context` 的参数，用于读取当前工作间内的脚本上下文。
class ReadScriptContextArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


# FastAPI 响应模型

# 读取条目时解析出的 PR 序列或 AE 合成的 ID 和名称。
class ScriptTimeline(TypedDict):
    id: str | int
    name: str | None


# 脚本详情中的单个条目，包含放置时间、实际关联素材和布局。
class ScriptItem(TypedDict):
    script_item_id: str
    chapter_id: str
    position: int
    text: str
    type: str
    start_seconds: float
    end_seconds: float
    placement_seconds: float
    duration_seconds: float
    timeline_id: str | int | None
    scene_layout_id: str | None
    scene_layout: SceneLayoutView | None
    timeline: ScriptTimeline | None
    audio_element_ids: list[str]
    other_element_ids: list[str]
    planned_audio_element_ids: list[str]
    planned_other_element_ids: list[str]


# 脚本详情中的章节，包含章节内条目的顺序和内容。
class ScriptChapter(TypedDict):
    chapter_id: str
    script_id: str
    name: str
    position: int
    script_item_ids: list[str]
    items: list[ScriptItem]


# PR、AE 工程详情及工作间脚本接口共用的脚本树。
class Script(TypedDict):
    script_id: str
    project_id: str
    project_type: ProjectType
    name: str
    chapter_ids: list[str]
    chapters: list[ScriptChapter]


# 脚本条目 PATCH 返回的更新后脚本，附带本次修改的条目 ID。
class EditedScript(Script):
    script_item_id: str


# 工作间脚本响应中单个宿主的绑定工程、当前脚本和脚本列表。
class WorkspaceProjectScripts(TypedDict):
    project_id: str | None
    script_id: str | None
    scripts: list[Script]


# `GET /api/workspace/scripts` 的响应，按 PR 和 AE 提供脚本数据。
class WorkspaceScripts(TypedDict):
    pr: WorkspaceProjectScripts
    ae: WorkspaceProjectScripts
