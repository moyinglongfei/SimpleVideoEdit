from typing import Annotated, Literal, NotRequired, TypedDict

from pydantic import AfterValidator, AliasChoices, BaseModel, ConfigDict, Field, JsonValue, model_validator

from .ae_project import CompId, SwitchCompositionArgs
from .layout import LayoutIdReference, LayoutReference
from .script import ScriptPlacementArgs

# 共用值类型及输入模型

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


# 嵌在放置和更新图层的参数中，描述位置、比例、旋转等变换。
class LayerTransformArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    anchor_point: Vector | None = None
    position: Vector | None = None
    scale_percent: Vector | None = None
    rotation_degrees: Finite | None = None
    opacity_percent: Opacity | None = None


# 图层删除、效果和关键帧工具共用的合成及图层定位参数。
class LayerArgs(SwitchCompositionArgs):
    layer_id: CompId = Field(description="AE 的稳定图层 ID，可从 ae_read_project 获取。")


# 放置元素或预合成的基础参数，描述目标合成、时间和图层变换。
class PlaceLayerArgs(SwitchCompositionArgs, ScriptPlacementArgs):
    layer_name: str | None = Field(default=None, pattern=r"\S")
    placement_seconds: NonnegativeSeconds = Field(
        default=0, validation_alias=AliasChoices("placement_seconds", "start_seconds"),
        description="从合成起点算起的放置时间，单位为秒。",
    )
    duration_seconds: PositiveSeconds | None = Field(default=None, description="省略时使用合成和源素材范围内的剩余时长。")
    transform: LayerTransformArgs | None = None
    layout: LayoutReference | LayoutIdReference | None = Field(
        default=None, description="使用布局区域中心作为图层位置，替代 transform.position。有顶层 script_item_id 时只需 layout_id。",
    )

    @model_validator(mode="after")
    def check_layout(self) -> "PlaceLayerArgs":
        if self.layout is not None and self.transform is not None and self.transform.position is not None:
            raise ValueError("使用 layout 时请省略 transform.position。")
        return self


# `copy_layer` 的参数，可在原合成内复制，也可指定目标合成。
class CopyLayerArgs(LayerArgs):
    target_comp_id: CompId | None = Field(default=None, description="目标合成 ID，省略时在原合成内复制。")
    target_index: int | None = Field(default=None, ge=1, description="目标图层顺序，顶部为 1。")


# `move_layer` 的参数，用于将图层移到另一个合成。
class MoveLayerArgs(CopyLayerArgs):
    target_comp_id: CompId = Field(description="与来源不同的目标合成 ID。")

    @model_validator(mode="after")
    def check_target(self) -> "MoveLayerArgs":
        if self.target_comp_id == self.comp_id:
            raise ValueError("目标合成须与源合成不同，合成内调整顺序时用 update_layer。")
        return self


# `read_layer` 的参数，可读取单个图层或合成中的全部图层，支持查询缓存。
class ReadLayerArgs(SwitchCompositionArgs):
    layer_id: CompId | None = Field(default=None, description="省略时按面板顺序返回合成的所有图层。")
    cached: bool = Field(default=False, description="为 true 时从 SQLite 读取工作间 AE 工程上次同步的数据。")

    @model_validator(mode="after")
    def check_cache_target(self) -> "ReadLayerArgs":
        if self.cached and self.project_path is not None:
            raise ValueError("读取缓存时请使用当前工作间工程或传入 project_id。")
        return self


# `update_layer` 的参数，用于修改图层变换、文本、音频和轨道遮罩等属性。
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


# 遮罩和路径编辑参数共用的曲线几何，描述顶点及控制柄。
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


# `place_mask` 的参数，在指定图层上创建遮罩。
class PlaceMaskArgs(LayerArgs):
    path: BezierPath
    name: str | None = Field(default=None, pattern=r"\S")
    mask_mode: Literal["none", "add", "subtract", "intersect", "lighten", "darken", "difference"] = "add"
    inverted: bool = False


# 嵌在 `EditPathArgs` 中，记录某一时间点的贝塞尔路径。
class PathKeyframe(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    time_seconds: NonnegativeSeconds
    value: BezierPath
    interpolation: Literal["linear", "hold", "bezier"] | None = None


# `edit_path` 的参数，用于定位并更新遮罩或形状路径。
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


# FastAPI 响应模型

# AE 工程详情中关键帧已记录的时间缓动手柄。
class KeyframeEase(TypedDict):
    speed: float
    influence: float


# AE 图层动画中的单个关键帧，包含已记录的值、插值和切线。
class KeyframeSnapshot(TypedDict):
    time_seconds: float
    value: JsonValue
    in_interpolation: str
    out_interpolation: str
    in_ease: NotRequired[list[KeyframeEase]]
    out_ease: NotRequired[list[KeyframeEase]]
    temporal_auto_bezier: NotRequired[bool]
    temporal_continuous: NotRequired[bool]
    in_spatial_tangent: NotRequired[list[float]]
    out_spatial_tangent: NotRequired[list[float]]
    spatial_auto_bezier: NotRequired[bool]
    spatial_continuous: NotRequired[bool]
    roving: NotRequired[bool]


# 图层效果参数、形状路径和遮罩路径共用的属性路径及取值。
class LayerProperty(TypedDict):
    property_path: list[str | int]
    value: JsonValue


# AE 工程详情中某项图层变换属性的值、关键帧数量和表达式状态。
class PropertySnapshot(TypedDict):
    value: JsonValue
    expression_enabled: bool
    keyframe_count: int


# AE 工程详情中带关键帧或表达式的单项图层属性。
class LayerAnimation(TypedDict):
    property_path: list[str | int]
    name: str
    match_name: str
    value_type: str
    can_keyframe: bool
    can_set_value: bool
    spatial: bool
    expression_enabled: bool
    keyframe_count: int
    expression: NotRequired[str]
    keyframes: NotRequired[list[KeyframeSnapshot]]


# AE 工程详情中一个图层效果及其静态参数。
class LayerEffect(TypedDict):
    index: int
    name: str
    match_name: str
    enabled: bool
    parameters: list[LayerProperty]


# AE 工程详情中单个遮罩的模式、反相状态和路径。
class LayerMask(TypedDict):
    index: int
    name: str
    mode: str
    inverted: bool
    path: LayerProperty


# AE 图层引用的源合成或素材，可带已登记的素材 ID。
class LayerSource(TypedDict):
    kind: Literal["composition", "footage"]
    name: str
    comp_id: NotRequired[int]
    item_id: NotRequired[int]
    path: NotRequired[str | None]
    missing: NotRequired[bool]
    element_id: NotRequired[str | None]


# AE 文字图层读取结果中的字体、字号和填充色。
class LayerTextStyle(TypedDict):
    font: str
    font_size: float
    fill_color: list[float] | None
    tracking: NotRequired[float | None]
    leading: NotRequired[float | None]
    baseline_shift: NotRequired[float | None]
    justification: NotRequired[Literal["left", "center", "right"] | None]
    apply_stroke: NotRequired[bool | None]
    stroke_color: NotRequired[list[float] | None]
    stroke_width: NotRequired[float | None]
    stroke_over_fill: NotRequired[bool | None]


# AE 工程详情中合成的图层快照，供前端展示图层和属性。
class Layer(TypedDict):
    layer_id: int | None
    index: int
    name: str
    kind: str
    in_point_seconds: float
    out_point_seconds: float
    start_time_seconds: float
    stretch_percent: float
    enabled: NotRequired[bool]
    locked: NotRequired[bool]
    solo: NotRequired[bool]
    shy: NotRequired[bool]
    parent_layer_id: NotRequired[int | None]
    parent_layer_index: NotRequired[int | None]
    track_matte_layer_id: NotRequired[int | None]
    track_matte_type: NotRequired[TrackMatteType | None]
    has_video: NotRequired[bool]
    has_audio: NotRequired[bool | None]
    audio_enabled: NotRequired[bool | None]
    three_d_layer: NotRequired[bool | None]
    time_remap_enabled: NotRequired[bool | None]
    width: NotRequired[int | None]
    height: NotRequired[int | None]
    blending_mode: NotRequired[str | None]
    label: NotRequired[int]
    comment: NotRequired[str]
    source: NotRequired[LayerSource | None]
    transform: NotRequired[dict[str, PropertySnapshot]]
    effects: NotRequired[list[LayerEffect]]
    animation: NotRequired[list[LayerAnimation]]
    masks: NotRequired[list[LayerMask]]
    shape_paths: NotRequired[list[LayerProperty]]
    text: NotRequired[str | None]
    text_style: NotRequired[LayerTextStyle | None]
    comp_id: NotRequired[int]
    element_id: NotRequired[str | None]
    opacity_percent: NotRequired[float | None]
    edited_at: NotRequired[str]
    edit_version: NotRequired[int | None]
