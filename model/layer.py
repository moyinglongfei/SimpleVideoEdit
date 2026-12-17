from typing import Annotated, Literal

from pydantic import AfterValidator, AliasChoices, BaseModel, ConfigDict, Field, model_validator

from .ae_project import CompId, SwitchCompositionArgs

Finite = Annotated[float, Field(allow_inf_nan=False)]
LayerTime = Annotated[float, Field(ge=-10800, le=10800, allow_inf_nan=False)]
Opacity = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Vector = Annotated[list[Finite], Field(min_length=2, max_length=3)]
NonnegativeSeconds = Annotated[float, Field(ge=0, le=10800, allow_inf_nan=False)]
PositiveSeconds = Annotated[float, Field(gt=0, le=10800, allow_inf_nan=False)]
PropertyPath = Annotated[list[Annotated[int, Field(ge=1)] | Annotated[str, Field(pattern=r"\S")]],
                         Field(min_length=1, max_length=32)]
PathPoint = Annotated[list[Finite], Field(min_length=2, max_length=2)]
TrackMatteType = Literal["alpha", "alpha_inverted", "luma", "luma_inverted"]


def _valid_stretch(value: float) -> float:
    if abs(value) < 1:
        raise ValueError("伸缩百分比的绝对值至少为 1。")
    return value


class LayerTransformArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    anchor_point: Vector | None = None
    position: Vector | None = None
    scale_percent: Vector | None = None
    rotation_degrees: Finite | None = None
    opacity_percent: Opacity | None = None


class LayerArgs(SwitchCompositionArgs):
    layer_id: CompId = Field(description="AE 的稳定图层 ID，可从 ae_read_project 获取。")


class PlaceLayerArgs(SwitchCompositionArgs):
    layer_name: str | None = Field(default=None, pattern=r"\S")
    placement_seconds: NonnegativeSeconds = Field(
        default=0, validation_alias=AliasChoices("placement_seconds", "start_seconds"),
        description="从合成起点算起的放置时间，单位为秒。",
    )
    duration_seconds: PositiveSeconds | None = Field(default=None, description="省略时使用合成和源素材范围内的剩余时长。")
    transform: LayerTransformArgs | None = None


class CopyLayerArgs(LayerArgs):
    target_comp_id: CompId | None = Field(default=None, description="目标合成 ID，省略时在原合成内复制。")
    target_index: int | None = Field(default=None, ge=1, description="目标图层顺序，顶部为 1。")


class MoveLayerArgs(CopyLayerArgs):
    target_comp_id: CompId = Field(description="与来源不同的目标合成 ID。")

    @model_validator(mode="after")
    def check_target(self) -> "MoveLayerArgs":
        if self.target_comp_id == self.comp_id:
            raise ValueError("目标合成须与源合成不同，合成内调整顺序时用 update_layer。")
        return self


class ReadLayerArgs(SwitchCompositionArgs):
    layer_id: CompId | None = Field(default=None, description="省略时按面板顺序返回合成的所有图层。")
    cached: bool = Field(default=False, description="为 true 时从 SQLite 读取工作间 AE 工程上次同步的数据。")

    @model_validator(mode="after")
    def check_cache_target(self) -> "ReadLayerArgs":
        if self.cached and self.project_path is not None:
            raise ValueError("读取缓存时请使用当前工作间工程或传入 project_id。")
        return self


class UpdateLayerArgs(LayerArgs):
    name: str | None = Field(default=None, pattern=r"\S")
    index: int | None = Field(default=None, ge=1, description="目标图层顺序，顶部为 1。")
    in_point_seconds: LayerTime | None = None
    out_point_seconds: LayerTime | None = None
    start_time_seconds: LayerTime | None = Field(default=None, description="素材起点在合成时间中的位置。")
    stretch_percent: Annotated[float, Field(ge=-9900, le=9900, allow_inf_nan=False), AfterValidator(_valid_stretch)] | None = None
    enabled: bool | None = None
    three_d_layer: bool | None = Field(default=None, description="开启或关闭支持此开关的图层的三维模式。转回二维会移除 AE 的三维专属属性及其动画。")
    audio_enabled: bool | None = None
    locked: bool | None = None
    solo: bool | None = None
    shy: bool | None = None
    parent_layer_id: CompId | None = Field(default=None, description="同一合成内的父图层 ID，显式传 null 时解除父子关系。")
    blending_mode: str | None = Field(default=None, pattern=r"^[a-zA-Z][a-zA-Z0-9_]*$",
                                     description="AE 混合模式，例如 normal、multiply、screen 或 soft_light。")
    track_matte_layer_id: CompId | None = Field(default=None, description="同一合成内的轨道遮罩图层 ID。显式传 null 时解除遮罩。")
    track_matte_type: TrackMatteType | None = Field(default=None, description="遮罩类型。省略时保留原类型，首次设置使用 alpha。")
    text: str | None = Field(default=None, description="原生文字层的新文字内容。")
    transform: LayerTransformArgs | None = None

    @model_validator(mode="after")
    def check_time_span(self) -> "UpdateLayerArgs":
        if self.in_point_seconds is not None and self.out_point_seconds is not None:
            if self.out_point_seconds <= self.in_point_seconds:
                raise ValueError("出点必须晚于入点。")
        if "track_matte_layer_id" in self.model_fields_set and self.track_matte_layer_id is None and self.track_matte_type is not None:
            raise ValueError("解除遮罩时无需指定遮罩类型。")
        return self


class BezierPath(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    vertices: list[PathPoint] = Field(min_length=2, description="图层自身坐标系中的 [x, y] 顶点。")
    in_tangents: list[PathPoint] | None = Field(default=None, description="每个顶点的相对入切线，省略时为直线。")
    out_tangents: list[PathPoint] | None = Field(default=None, description="每个顶点的相对出切线，省略时为直线。")
    closed: bool = True

    @model_validator(mode="after")
    def check_tangents(self) -> "BezierPath":
        for tangents in (self.in_tangents, self.out_tangents):
            if tangents is not None and len(tangents) != len(self.vertices):
                raise ValueError("切线数量必须与顶点数量一致。")
        if self.in_tangents is None:
            self.in_tangents = [[0, 0] for _ in self.vertices]
        if self.out_tangents is None:
            self.out_tangents = [[0, 0] for _ in self.vertices]
        return self


class PlaceMaskArgs(LayerArgs):
    path: BezierPath
    name: str | None = Field(default=None, pattern=r"\S")
    mask_mode: Literal["none", "add", "subtract", "intersect", "lighten", "darken", "difference"] = "add"
    inverted: bool = False


class PathKeyframe(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    time_seconds: NonnegativeSeconds
    value: BezierPath
    interpolation: Literal["linear", "hold", "bezier"] | None = None


class EditPathArgs(LayerArgs):
    property_path: PropertyPath = Field(description="蒙版路径或贝塞尔形状路径的完整属性路径。")
    path: BezierPath | None = None
    keyframes: list[PathKeyframe] | None = Field(default=None, min_length=1, max_length=500)
    replace_existing: bool = False

    @model_validator(mode="after")
    def check_edit(self) -> "EditPathArgs":
        if (self.path is None) == (self.keyframes is None):
            raise ValueError("请提供 path 或 keyframes 中的一项。")
        if self.keyframes is None and self.replace_existing:
            raise ValueError("replace_existing 仅用于关键帧。")
        times = [frame.time_seconds for frame in self.keyframes or []]
        if any(b - a <= 1e-6 for a, b in zip(times, times[1:])):
            raise ValueError("关键帧必须按时间严格递增，并且不能重叠。")
        return self
