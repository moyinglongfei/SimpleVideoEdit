"""时间轴片段的定位、查询和编辑模型。"""

from typing import Literal

from pydantic import AliasChoices, ConfigDict, Field, model_validator

from .pr_element import ElementArgs, ElementTargetArgs
from .pr_project import ProjectEditArgs


class EffectClipArgs(ElementTargetArgs):
    clip_id: str = Field(pattern=r"\S", description="读取工程或放置工具返回的轨道片段 ID。")
    track_type: Literal["video", "audio"] = Field(default="video", description="片段所在轨道类型。")


class ReadClipArgs(EffectClipArgs):
    pass


class ClipEditArgs(EffectClipArgs, ProjectEditArgs):
    model_config = ConfigDict(allow_inf_nan=False)


class MoveClipArgs(ClipEditArgs):
    placement_seconds: float = Field(
        ge=0, validation_alias=AliasChoices("placement_seconds", "start_seconds"),
        description="片段在当前轨道上的新起点，单位为秒。",
    )


class MoveClipTrackArgs(EffectClipArgs, ProjectEditArgs):
    target_track: int = Field(ge=1, description="同类型的目标轨道号，从 1 开始。片段时间位置保持原样。")


class CutClipArgs(ClipEditArgs):
    cut_seconds: float = Field(ge=0, description="从序列起点计时的切点，须位于片段内部。")
    keep: Literal["both", "left", "right"] = Field(default="both", description="保留两段、左段或右段。")


class SetClipSpeedArgs(ClipEditArgs):
    speed: float = Field(gt=0, description="播放速度倍率，例如 2 为两倍速，0.5 为半速。")


class EditClipPropertiesArgs(ElementArgs):
    clip_id: str = Field(pattern=r"\S", description="需要编辑画面属性的视频片段 ID。")

    @model_validator(mode="after")
    def require_property(self) -> "EditClipPropertiesArgs":
        if all(value is None for value in (self.layout, self.position, self.scale_percent, self.rotation_degrees, self.opacity_percent)):
            raise ValueError("至少填写一项画面属性。")
        return self


class CopyClipArgs(ClipEditArgs):
    placement_seconds: float = Field(ge=0, description="副本在当前序列中的起点。")
    target_track: int | None = Field(default=None, ge=1, description="同类型的目标轨道号，省略时使用原轨道。")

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
