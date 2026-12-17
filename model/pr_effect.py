"""效果目录、转场和关键帧模型。"""

from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .clip import EffectClipArgs
from .layout import LayoutReference
from .pr_element import ElementTargetArgs, Position
from .pr_project import ProjectEditArgs


# 输入模型

# `pr_read_effects` 的参数，用于触发 PR 效果目录同步。
class PrReadEffectsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


EffectName = Annotated[str, StringConstraints(pattern=r"\S")]


# `pr_read_effect_parameters` 的参数，用于读取片段的效果参数及组件索引。
class PrReadEffectParametersArgs(EffectClipArgs):
    component_index: int | None = Field(default=None, ge=0, description="可选。只读取指定的组件编号，从 0 开始。")
    effect_name: str | None = Field(default=None, pattern=r"\S", description="可选。按效果显示名称或内部名称筛选。")


# `add_clip_effect` 的参数，用于给指定片段添加效果。
class AddClipEffectArgs(EffectClipArgs, ProjectEditArgs):
    effect_name: str = Field(pattern=r"\S", description="Premiere 效果目录中的准确名称。")


# `add_transition` 的参数，用于定位切点并设置转场时长。
class AddTransitionArgs(ElementTargetArgs, ProjectEditArgs):
    left_clip_id: str = Field(pattern=r"\S", description="切点前的片段 ID。")
    right_clip_id: str = Field(pattern=r"\S", description="切点后的片段 ID。")
    track_type: Literal["video", "audio"] = Field(default="video", description="两个片段共有的轨道类型。")
    effect_name: str = Field(pattern=r"\S", description="Premiere 过渡效果的准确名称。")
    duration_frames: int = Field(ge=1, description="转场的总帧数，按序列帧率计算。")
    cut_frame: int | None = Field(default=None, ge=0, description="切点距转场开始的帧数，省略时取中点。")

    @model_validator(mode="after")
    def check_cut(self) -> "AddTransitionArgs":
        if self.left_clip_id == self.right_clip_id:
            raise ValueError("请指定两个不同的片段。")
        if self.cut_frame is not None and self.cut_frame > self.duration_frames:
            raise ValueError("cut_frame 不能超过转场总帧数。")
        return self


# `AddKeyframesArgs` 中单个 PR 关键帧的时间和值，位置也可来自布局区域。
class PrKeyframe(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    time_seconds: float = Field(ge=0, description="从序列起点计时的秒数，自动对齐至最近一帧。")
    value: float | bool | str | list[float] | Position | None = Field(
        default=None, description="使用参数查询返回的值类型。位置也可用 {x, y}。",
    )
    layout: LayoutReference | None = Field(default=None, description="只用于 property=position，取矩形中心作为此帧的坐标。")

    @model_validator(mode="after")
    def check_source(self) -> "PrKeyframe":
        if (self.value is None) == (self.layout is None):
            raise ValueError("每个关键帧须提供 value 或 layout 中的一项。")
        return self


# `pr_add_keyframes` 的参数，用于为片段属性添加关键帧。
class AddKeyframesArgs(EffectClipArgs, ProjectEditArgs):
    component_index: int | None = Field(default=None, ge=0, description="效果参数查询返回的组件编号。")
    parameter_index: int | None = Field(default=None, ge=0, description="该组件内的参数编号。")
    component_match_name: str | None = Field(default=None, pattern=r"\S", description="可选。核对组件的内部名称。")
    parameter_name: str | None = Field(default=None, pattern=r"\S", description="可选。核对参数的显示名称。")
    property: Literal["position", "scale_percent", "rotation_degrees", "opacity_percent"] | None = Field(
        default=None, description="视频内置属性的兼容简写，与组件、参数编号二选一。",
    )
    keyframes: list[PrKeyframe] = Field(min_length=1, description="要添加或更新的关键帧。同一帧只传一个值。")

    @model_validator(mode="after")
    def check_values(self) -> "AddKeyframesArgs":
        if self.property is None:
            if self.component_index is None or self.parameter_index is None:
                raise ValueError("请提供组件编号和参数编号。")
            if any(keyframe.layout is not None for keyframe in self.keyframes):
                raise ValueError("layout 仅支持 property=position 的内置位置关键帧。")
            return self
        if self.track_type != "video" or any(field is not None for field in (
            self.component_index, self.parameter_index, self.component_match_name, self.parameter_name,
        )):
            raise ValueError("内置属性简写只用于视频片段，且不能与组件、参数编号同时使用。")
        for keyframe in self.keyframes:
            value = keyframe.value
            if self.property == "position":
                if keyframe.layout is None and not isinstance(value, Position):
                    raise ValueError("位置关键帧需要包含 x 和 y，或指定 layout。")
            elif not isinstance(value, float):
                raise ValueError("缩放、旋转和不透明度关键帧需要数值。")
            elif self.property == "scale_percent" and not 0 < value <= 1000:
                raise ValueError("缩放必须大于 0 且不超过 1000。")
            elif self.property == "opacity_percent" and not 0 <= value <= 100:
                raise ValueError("不透明度必须在 0 到 100 之间。")
        return self


# 宿主桥接数据

# PR 效果目录同步时校验宿主桥接返回的原始目录。
class PremiereEffects(BaseModel):
    model_config = ConfigDict(strict=True)

    premiere_version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+")]
    video_effects: list[EffectName]
    video_transitions: list[EffectName]


# FastAPI 响应模型

# `GET /api/effects` 返回的单条 PR 效果或转场目录记录。
class PremiereEffect(TypedDict):
    category: Literal["video_effect", "video_transition"]
    name: str
    premiere_version: str
    synced_at: str


__all__ = [
    "AddClipEffectArgs",
    "AddKeyframesArgs",
    "AddTransitionArgs",
    "EffectName",
    "PrKeyframe",
    "PremiereEffects",
    "PrReadEffectParametersArgs",
    "PrReadEffectsArgs",
]
