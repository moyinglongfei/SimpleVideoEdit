from typing import Annotated, Literal

from pydantic import Field, model_validator

from .ae_layer import NonnegativeSeconds, PlaceLayerArgs
from .ae_project import AfterEffectsAppArgs

ColorChannel = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
RGB = Annotated[list[ColorChannel], Field(min_length=3, max_length=3)]
Size = Annotated[float, Field(gt=0, le=30000, allow_inf_nan=False)]


class FootageElementArgs(AfterEffectsAppArgs):
    kind: Literal["image", "video", "audio"]
    media_path: str | None = Field(default=None, pattern=r"\S")
    element_id: str | None = Field(default=None, pattern=r"\S")
    source_start_seconds: NonnegativeSeconds = 0

    @model_validator(mode="after")
    def check_source(self) -> "FootageElementArgs":
        if (self.media_path is None) == (self.element_id is None):
            raise ValueError("请提供 media_path 或 element_id 中的一项。")
        if self.kind == "image" and self.source_start_seconds != 0:
            raise ValueError("静态图片的素材入点必须为 0。")
        return self


class TextElementArgs(AfterEffectsAppArgs):
    kind: Literal["text"]
    text: str = Field(min_length=1)
    font: str | None = Field(default=None, pattern=r"\S", description="字体 PostScript 名称。")
    font_size: float = Field(default=72, ge=0.1, le=1296, allow_inf_nan=False)
    fill_color: RGB = [1.0, 1.0, 1.0]


class ShapeElementArgs(AfterEffectsAppArgs):
    kind: Literal["shape"]
    shape: Literal["rectangle", "ellipse", "triangle"] = "rectangle"
    width: Size = 300
    height: Size = 200
    fill_color: RGB = [1.0, 1.0, 1.0]
    roundness: Annotated[float, Field(ge=0, le=15000, allow_inf_nan=False)] = 0

    @model_validator(mode="after")
    def check_shape(self) -> "ShapeElementArgs":
        if self.shape != "rectangle" and self.roundness:
            raise ValueError("roundness 仅用于矩形。")
        return self


class SolidElementArgs(AfterEffectsAppArgs):
    kind: Literal["solid", "adjustment_layer"]
    fill_color: RGB = [1.0, 1.0, 1.0]


class NullElementArgs(AfterEffectsAppArgs):
    kind: Literal["null"]


class PlaceElementArgs(PlaceLayerArgs):
    element: Annotated[
        FootageElementArgs | TextElementArgs | ShapeElementArgs | SolidElementArgs | NullElementArgs,
        Field(discriminator="kind"),
    ]
