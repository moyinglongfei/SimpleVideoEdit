from typing import Annotated, Literal

from pydantic import Field, model_validator

from .layer import Finite, NonnegativeSeconds, Opacity, PathPoint, PlaceLayerArgs
from .ae_project import AfterEffectsAppArgs

# 输入模型

ColorChannel = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
RGB = Annotated[list[ColorChannel], Field(min_length=3, max_length=3)]
Size = Annotated[float, Field(gt=0, le=30000, allow_inf_nan=False)]


# `place_element` 的素材分支，用于导入图片、视频和音频。
class FootageElementArgs(AfterEffectsAppArgs):
    kind: Literal["image", "video", "audio"]
    media_path: str | None = Field(default=None, pattern=r"\S")
    element_id: str | None = Field(default=None, pattern=r"\S")
    source_start_seconds: NonnegativeSeconds = 0
    import_mode: Literal["footage", "layered"] | None = Field(
        default=None, description="默认按素材导入。仅 PSD 图片可传 layered，保留各图层的尺寸并创建预合成。",
    )

    @model_validator(mode="after")
    def check_source(self) -> "FootageElementArgs":
        if (self.media_path is None) == (self.element_id is None):
            raise ValueError("请提供 media_path 或 element_id 中的一项。")
        if self.kind == "image" and self.source_start_seconds != 0:
            raise ValueError("静态图片的素材入点必须为 0。")
        if self.import_mode == "layered" and self.kind != "image":
            raise ValueError("layered 导入模式仅用于 PSD 图片。")
        return self


# `place_element` 的文字分支，描述文本内容和字体样式。
class TextElementArgs(AfterEffectsAppArgs):
    kind: Literal["text"]
    text: str = Field(min_length=1)
    font: str | None = Field(default=None, pattern=r"\S", description="字体 PostScript 名称。")
    font_size: float = Field(default=72, ge=0.1, le=1296, allow_inf_nan=False)
    fill_color: RGB | None = [1.0, 1.0, 1.0]
    tracking: Finite | None = Field(default=None, description="AE 字距，单位为千分之一 em。")
    leading: Size | None = Field(default=None, description="手动行距，单位为像素。省略使用自动行距。")
    baseline_shift: Finite | None = None
    justification: Literal["left", "center", "right"] | None = None
    stroke_color: RGB | None = None
    stroke_width: Annotated[float, Field(gt=0, le=1000, allow_inf_nan=False)] | None = None
    stroke_over_fill: bool | None = None


class ShapeRepeaterArgs(AfterEffectsAppArgs):
    copies: Annotated[float, Field(gt=0, le=1000, allow_inf_nan=False)] = 3
    offset: Finite = 0
    anchor_point: PathPoint | None = None
    position: PathPoint | None = None
    scale_percent: PathPoint | None = None
    rotation_degrees: Finite | None = None
    start_opacity_percent: Opacity | None = None
    end_opacity_percent: Opacity | None = None


# `place_element` 的形状分支，描述几何尺寸、填充和矩形圆角。
class ShapeElementArgs(AfterEffectsAppArgs):
    kind: Literal["shape"]
    shape: Literal["rectangle", "ellipse", "triangle"] = "rectangle"
    width: Size = 300
    height: Size = 200
    fill_color: RGB | None = [1.0, 1.0, 1.0]
    stroke_color: RGB | None = None
    stroke_width: Annotated[float, Field(gt=0, le=1000, allow_inf_nan=False)] | None = None
    stroke_opacity_percent: Opacity = 100
    repeater: ShapeRepeaterArgs | None = None
    roundness: Annotated[float, Field(ge=0, le=15000, allow_inf_nan=False)] = 0

    @model_validator(mode="after")
    def check_shape(self) -> "ShapeElementArgs":
        if self.shape != "rectangle" and self.roundness:
            raise ValueError("roundness 仅用于矩形。")
        return self


# `place_element` 的纯色层和调整层分支。
class SolidElementArgs(AfterEffectsAppArgs):
    kind: Literal["solid", "adjustment_layer"]
    fill_color: RGB = [1.0, 1.0, 1.0]


# `place_element` 的空对象分支。
class NullElementArgs(AfterEffectsAppArgs):
    kind: Literal["null"]


# `place_element` 的摄像机分支，可指定初始观察目标。
class CameraElementArgs(AfterEffectsAppArgs):
    kind: Literal["camera"]
    point_of_interest: list[Finite] | None = Field(
        default=None, min_length=2, max_length=2, description="初始观察目标的合成坐标 [x, y]，默认是合成中心。",
    )


# `place_element` 的灯光分支，描述灯光类型、颜色和强度。
class LightElementArgs(AfterEffectsAppArgs):
    kind: Literal["light"]
    light_type: Literal["spot", "point", "parallel", "ambient"] = "spot"
    color: RGB | None = Field(default=None, description="灯光颜色 [r, g, b]，各分量取 0 到 1。")
    intensity_percent: Finite | None = Field(default=None, description="灯光强度百分比，100 表示 100%。")


# `place_element` 的入口参数，按 `element.kind` 选择新建或导入的元素类型。
class PlaceElementArgs(PlaceLayerArgs):
    element: Annotated[
        FootageElementArgs | TextElementArgs | ShapeElementArgs | SolidElementArgs | NullElementArgs
        | CameraElementArgs | LightElementArgs,
        Field(discriminator="kind"),
    ]
