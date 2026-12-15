from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .pr_project import ProjectArgs

ElementId = Annotated[str, StringConstraints(pattern=r"\S")]
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ScriptItemDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(pattern=r"\S", description="本段要展示的文字或制作说明。间隔也要写明用途。")
    type: RequiredText = Field(description="自定义条目类型，例如展示图片、展示视频、间隔或快速字幕。")
    duration_seconds: float | None = Field(
        default=None, gt=0, allow_inf_nan=False,
        description="持续秒数，例如 2.5。快速字幕可省略，由程序计算。其他类型（包括间隔）必须明确给出。",
    )
    audio_element_ids: list[ElementId] = Field(default_factory=list, description="当前工程中引用的音频素材 ID，可填多个。")
    other_element_ids: list[ElementId] = Field(default_factory=list, description="当前工程中引用的其他素材 ID，可填多个。")


class ChapterDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: RequiredText = Field(description="章节名称。")
    items: list[ScriptItemDraft] = Field(
        min_length=1, description="按时间顺序列出本章条目。停顿和留白写成独立的间隔条目。",
    )


class ScriptDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: RequiredText = Field(description="脚本名称。")
    chapters: list[ChapterDraft] = Field(
        min_length=1, description="按时间顺序列出章节。所有条目的时间从 0 秒累加，进入下一章时继续累加。",
    )


class CreateScriptArgs(ScriptDraft, ProjectArgs):
    pass


class AECreateScriptArgs(CreateScriptArgs):
    project_id: RequiredText | None = Field(default=None, description="默认使用当前工作间的 AE 工程。传入时核对工程 ID。")


class ScriptItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str | None = Field(default=None, pattern=r"\S", description="新的文字或制作说明。")
    type: RequiredText | None = Field(default=None, description="新的条目类型。")
    audio_element_ids: list[ElementId] | None = Field(default=None, description="替换音频素材列表。传空数组清空。")
    other_element_ids: list[ElementId] | None = Field(default=None, description="替换其他素材列表。传空数组清空。")
    duration_seconds: float | None = Field(
        default=None, gt=0, allow_inf_nan=False, description="新的持续秒数。省略时沿用当前时长。",
    )

    @model_validator(mode="after")
    def require_change(self) -> "ScriptItemPatch":
        if all(value is None for value in (self.text, self.type, self.audio_element_ids, self.other_element_ids,
                                           self.duration_seconds)):
            raise ValueError("请至少提供一项要修改的内容、素材或持续秒数。")
        return self


class EditScriptItemArgs(ProjectArgs, ScriptItemPatch):
    script_item_id: str = Field(pattern=r"\S", description="建脚本或读取工程返回的脚本条目 ID。")


class AEEditScriptItemArgs(EditScriptItemArgs):
    project_id: RequiredText | None = Field(default=None, description="默认使用当前工作间的 AE 工程。传入时核对工程 ID。")
