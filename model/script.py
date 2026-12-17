from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .ae_project import CompId
from .pr_project import ProjectArgs

RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TimelineId = RequiredText | CompId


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


class ChapterDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: RequiredText = Field(description="章节名称。")
    items: list[ScriptItemDraft] = Field(
        min_length=1, description="按时间顺序列出本章条目。停顿和留白写成独立的间隔条目。",
    )


class ScriptDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: RequiredText = Field(description="脚本名称。")
    timeline_id: TimelineId | None = Field(default=None, description="本次创建采用的默认 PR 序列 ID 或 AE 合成 ID，各条目可单独指定。")
    chapters: list[ChapterDraft] = Field(
        min_length=1, description="按时间顺序列出章节。所有条目的时间从 0 秒累加，进入下一章时继续累加。",
    )


class CreateScriptArgs(ScriptDraft, ProjectArgs):
    project_id: RequiredText = Field(description="当前工作间绑定的工程 ID，支持 PR 或 AE。")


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


class EditScriptItemArgs(ProjectArgs, ScriptItemPatch):
    project_id: RequiredText = Field(description="条目所属的工程 ID，支持当前工作间绑定的 PR 或 AE 工程。")
    script_item_id: str = Field(pattern=r"\S", description="建脚本或读取工程返回的脚本条目 ID。")


class ReadScriptContextArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
