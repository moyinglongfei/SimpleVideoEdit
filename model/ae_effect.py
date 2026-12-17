from typing import Annotated, Literal, TypedDict

from pydantic import Field, JsonValue, model_validator

from .layer import Finite, LayerArgs, NonnegativeSeconds, PropertyPath
from .ae_project import AfterEffectsAppArgs

# 输入模型

PropertyIndex = Annotated[int, Field(ge=1)]
PropertyName = Annotated[str, Field(pattern=r"\S")]
PuppetPosition = Annotated[list[Finite], Field(min_length=2, max_length=2)]
Influence = Annotated[float, Field(ge=0.1, le=100, allow_inf_nan=False)]
ControlTime = Annotated[float, Field(gt=0, lt=1, allow_inf_nan=False)]


# `ae_read_effects` 的参数，用于同步或查找 AE 效果目录。
class AeReadEffectsArgs(AfterEffectsAppArgs):
    cached: bool = Field(default=False, description="读取 SQLite 中上次同步的效果目录。")
    query: str | None = None


# `read_animation_presets` 的参数，用于查询 AE 动画预设。
class ReadPresetsArgs(AfterEffectsAppArgs):
    directory: str | None = Field(default=None, description="可选的自定义预设目录绝对路径。")
    query: str | None = None
    limit: int = Field(default=100, ge=1, le=1000)


# `apply_animation_preset` 的参数，指定目标图层和预设文件。
class ApplyPresetArgs(LayerArgs):
    preset_path: str = Field(pattern=r"\S")
    time_seconds: NonnegativeSeconds | None = None


# `apply_puppet_pins` 的参数，描述目标图层上的 Puppet Pin 数量和位置。
class ApplyPuppetPinsArgs(LayerArgs):
    pin_count: int = Field(ge=1, le=8, description="要创建的原生位置图钉数量。")
    positions: list[PuppetPosition] = Field(
        min_length=1, max_length=8,
        description="依次指定每颗钉的 [x, y]，单位为原合成像素，左上角为原点。",
    )

    @model_validator(mode="after")
    def check_positions(self) -> "ApplyPuppetPinsArgs":
        if len(self.positions) != self.pin_count or len({tuple(point) for point in self.positions}) != self.pin_count:
            raise ValueError("positions 须包含与 pin_count 一致的不同坐标。")
        return self


# `add_effect` 的参数，为目标图层指定要添加的效果。
class AddEffectArgs(LayerArgs):
    match_name: PropertyName = Field(description="AE 效果目录中的内部匹配名。")


# `delete_effect` 的参数，也是按效果实例定位的编辑模型基类。
class EffectArgs(LayerArgs):
    effect_index: PropertyIndex = Field(description="图层上效果实例的 1-based 顺序。")
    match_name: PropertyName | None = Field(default=None, description="可核对效果实例的匹配名。")


# `ae_read_effect_parameters` 的参数，用于读取效果参数及其属性路径。
class AeReadEffectParametersArgs(LayerArgs):
    effect_index: PropertyIndex | None = Field(default=None, description="省略时读取图层上的全部效果。")


# 嵌在 `UpdateEffectArgs` 中，描述一个效果参数的路径和值。
class EffectParameterValue(AfterEffectsAppArgs):
    property_path: PropertyPath = Field(description="从该效果实例开始的相对属性路径。")
    value: JsonValue


# `update_effect` 的参数，用于更新效果启用状态和参数值。
class UpdateEffectArgs(EffectArgs):
    enabled: bool | None = None
    parameters: list[EffectParameterValue] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def check_changes(self) -> "UpdateEffectArgs":
        if self.enabled is None and not self.parameters:
            raise ValueError("请指定启用状态或参数值。")
        return self


# `read_keyframe_properties` 的参数，可限定读取的属性或属性组。
class ReadKeyframePropertiesArgs(LayerArgs):
    property_path: PropertyPath | None = Field(default=None, description="按匹配名或 1-based 编号定位属性或属性组。")


# AE 关键帧输入中的单个时间缓动手柄，供 `EaseHandle` 复用。
class TemporalEase(AfterEffectsAppArgs):
    speed: Finite = Field(description="该属性单位每秒。")
    influence: Influence


EaseHandle = TemporalEase | Annotated[list[TemporalEase], Field(min_length=1, max_length=3)]


# AE 关键帧输入中的自定义缓动曲线控制点。
class CubicBezier(AfterEffectsAppArgs):
    x1: ControlTime
    y1: Finite
    x2: ControlTime
    y2: Finite


# `SetKeyframesArgs` 的单个关键帧，描述时间、属性值和插值设置。
class AeKeyframe(AfterEffectsAppArgs):
    time_seconds: NonnegativeSeconds = Field(description="从合成起点计时，保留小数秒。")
    value: JsonValue = Field(default=None, description="省略时使用现有值，只修改关键帧或插值手柄。")
    ease: str | None = Field(default=None, description="出段预设，如 power2.out，见 list_eases。")
    curve: CubicBezier | None = Field(default=None, description="从本帧到下一提交帧的归一化 cubic Bézier 曲线。")
    in_ease: EaseHandle | None = None
    out_ease: EaseHandle | None = None
    interpolation: Literal["linear", "hold", "bezier"] | None = None

    @model_validator(mode="after")
    def check_handles(self) -> "AeKeyframe":
        if self.ease is not None and self.curve is not None:
            raise ValueError("每段只能指定 ease 或 curve 中的一项。")
        if self.interpolation in {"linear", "hold"} and (self.in_ease is not None or self.out_ease is not None):
            raise ValueError("速度手柄需要 Bézier 插值。")
        return self


# `ae_add_keyframes` 的参数，指定目标属性和关键帧列表。
class SetKeyframesArgs(LayerArgs):
    property_path: PropertyPath = Field(description="从图层开始，完整的属性匹配名或 1-based 编号路径。")
    keyframes: list[AeKeyframe] = Field(min_length=1, max_length=500)
    ease: str | None = Field(default=None, description="相邻提交帧的默认缓动预设，可由每帧的 ease 或 curve 覆盖。")
    enable_time_remap: bool = Field(default=False, description="目标为 ADBE Time Remapping 时按需启用时间重映射。")
    replace_existing: bool = Field(default=False, description="按本次数据重建目标属性的关键帧。")

    @model_validator(mode="after")
    def check_times(self) -> "SetKeyframesArgs":
        if self.enable_time_remap and self.property_path != ["ADBE Time Remapping"]:
            raise ValueError("enable_time_remap 仅适用于 ADBE Time Remapping 属性。")
        times = [key.time_seconds for key in self.keyframes]
        if any(b - a <= 1e-6 for a, b in zip(times, times[1:])):
            raise ValueError("关键帧必须按时间严格递增，并且不能重叠。")
        if self.keyframes[-1].ease is not None or self.keyframes[-1].curve is not None:
            raise ValueError("最后一个关键帧没有出段，可使用 in_ease/out_ease 直接设置手柄。")
        return self


# FastAPI 响应模型

# `GET /api/ae/effects` 返回的单条效果目录记录。
class AfterEffectsEffect(TypedDict):
    match_name: str
    display_name: str
    category: str
    effect_version: str | None
    ae_version: str
    synced_at: str
