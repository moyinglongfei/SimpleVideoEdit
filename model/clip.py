"""时间轴片段的定位、查询和编辑模型。"""

from typing import Literal, TypedDict

from pydantic import AliasChoices, ConfigDict, Field, JsonValue, model_validator

from .pr_element import ElementArgs, ElementTargetArgs
from .pr_project import ProjectEditArgs


# 输入模型

# 片段读取、编辑和效果工具共用的片段定位参数。
class EffectClipArgs(ElementTargetArgs):
    clip_id: str = Field(pattern=r"\S", description="读取工程或放置工具返回的轨道片段 ID。")
    track_type: Literal["video", "audio"] = Field(default="video", description="片段所在轨道类型。")


# `read_clip` 的参数，用于读取指定轨道片段。
class ReadClipArgs(EffectClipArgs):
    pass


# 删除、移动、切割等片段编辑工具的基础参数。
class ClipEditArgs(EffectClipArgs, ProjectEditArgs):
    model_config = ConfigDict(allow_inf_nan=False)


# `move_clip` 的参数，用于指定片段在当前轨道上的新起点。
class MoveClipArgs(ClipEditArgs):
    placement_seconds: float = Field(
        ge=0, validation_alias=AliasChoices("placement_seconds", "start_seconds"),
        description="片段在当前轨道上的新起点，单位为秒。",
    )


# `move_clip_to_track` 的参数，用于指定目标轨道。
class MoveClipTrackArgs(EffectClipArgs, ProjectEditArgs):
    target_track: int = Field(ge=1, description="同类型的目标轨道号，从 1 开始。片段时间位置保持原样。")


# `cut_clip` 的参数，用于指定片段的切点。
class CutClipArgs(ClipEditArgs):
    cut_seconds: float = Field(ge=0, description="从序列起点计时的切点，须位于片段内部。")
    keep: Literal["both", "left", "right"] = Field(default="both", description="保留两段、左段或右段。")


# `set_clip_speed` 的参数，用于修改片段的速度。
class SetClipSpeedArgs(ClipEditArgs):
    speed: float = Field(gt=0, description="播放速度倍率，例如 2 为两倍速，0.5 为半速。")


# `edit_clip_properties` 的参数，用于修改指定视频片段的画面属性。
class EditClipPropertiesArgs(ElementArgs):
    clip_id: str = Field(pattern=r"\S", description="需要编辑画面属性的视频片段 ID。")

    @model_validator(mode="after")
    def require_property(self) -> "EditClipPropertiesArgs":
        if all(value is None for value in (self.layout, self.position, self.scale_percent, self.rotation_degrees, self.opacity_percent)):
            raise ValueError("至少填写一项画面属性。")
        return self


# `copy_clip` 的参数，用于在指定起点复制片段。
class CopyClipArgs(ClipEditArgs):
    placement_seconds: float = Field(ge=0, description="副本在当前序列中的起点。")
    target_track: int | None = Field(default=None, ge=1, description="同类型的目标轨道号，省略时使用原轨道。")


# FastAPI 响应模型

# PR 工程详情中轨道片段和转场共用的轨道编号与时间范围。
class TrackLocation(TypedDict):
    track_type: str
    track_number: int
    start_seconds: float
    end_seconds: float


# PR 工程详情 `clips` 中的片段，包含素材来源、剪辑区间和效果引用。
class Clip(TrackLocation):
    project_id: str
    sequence_id: str
    clip_id: str
    element_id: str
    name: str
    start_ticks: str
    end_ticks: str
    source_in_seconds: float | None
    source_out_seconds: float | None
    source_in_ticks: str | None
    source_out_ticks: str | None
    source_path: str | None
    opacity_percent: float | None
    properties: dict[str, JsonValue]
    effect_ids: list[str | None]
    transition_effect_ids: list[str]
    edited_at: str
    edit_version: int


__all__ = [
    "ClipEditArgs",
    "CopyClipArgs",
    "CutClipArgs",
    "EditClipPropertiesArgs",
    "EffectClipArgs",
    "MoveClipArgs",
    "MoveClipTrackArgs",
    "ReadClipArgs",
    "SetClipSpeedArgs",
]
