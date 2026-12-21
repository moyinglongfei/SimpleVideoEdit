from typing import Annotated, Literal, TypedDict

from pydantic import Field, model_validator

from utils.time import FRAME_RATES

from .layer import Finite, Layer, NonnegativeSeconds, PlaceLayerArgs
from .ae_project import CompId, AeReadProjectArgs, SwitchCompositionArgs


# 输入模型

# `create_composition` 的参数，描述新合成的尺寸、帧率和时长。
class CreateCompositionArgs(AeReadProjectArgs):
    comp_name: str = Field(pattern=r"\S", description="新合成的名称。")
    width: int = Field(default=1920, ge=4, le=30000)
    height: int = Field(default=1080, ge=4, le=30000)
    pixel_aspect: float = Field(default=1.0, ge=0.01, le=100, allow_inf_nan=False, description="像素宽高比。")
    duration_seconds: float = Field(default=10.0, gt=0, le=10800, allow_inf_nan=False)
    frame_rate: float = Field(default=30.0, ge=1, le=99, allow_inf_nan=False)
    drop_frame: bool = Field(default=False, description="使用丢帧时间码，仅支持 29.97 与 59.94 fps。")

    @model_validator(mode="after")
    def validate_timing(self) -> "CreateCompositionArgs":
        numerator, denominator, _ = FRAME_RATES.get(self.frame_rate, (self.frame_rate, 1, 0))
        if self.duration_seconds * numerator / denominator < 1 - 1e-9:
            raise ValueError("合成至少要包含一帧。")
        if self.drop_frame and self.frame_rate not in (29.97, 59.94):
            raise ValueError("丢帧时间码仅支持 29.97 与 59.94 fps。")
        return self


# `place_precomposition` 的参数，用于将已有合成放到另一个合成里。
class PlacePrecompositionArgs(PlaceLayerArgs):
    source_comp_id: CompId = Field(description="作为图层来源的合成 ID。")
    source_start_seconds: NonnegativeSeconds = 0


# `precompose_layers` 的参数，用于把选中的图层移入新预合成。
class PrecomposeLayersArgs(SwitchCompositionArgs):
    layer_ids: list[CompId] = Field(min_length=1, description="要移入新预合成的稳定图层 ID。")
    comp_name: str = Field(pattern=r"\S", description="新预合成的名称。")

    @model_validator(mode="after")
    def check_layer_ids(self) -> "PrecomposeLayersArgs":
        if len(set(self.layer_ids)) != len(self.layer_ids):
            raise ValueError("layer_ids 中不能重复指定同一图层。")
        return self


# `ae_capture_frame` 的参数，用于指定要预览的合成和时间。
class AeCaptureFrameArgs(AeReadProjectArgs):
    comp_id: CompId | None = Field(default=None, description="目标合成 ID，省略时使用当前活动合成。")
    time_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False,
                                      description="从合成起点算起的秒数。省略时使用播放头位置。")
    times_seconds: list[Annotated[float, Field(ge=0, allow_inf_nan=False)]] | None = Field(
        default=None, min_length=1, max_length=12, description="按顺序抓取多个时间点，合成为一张带标签的 PNG。",
    )
    resolution: Literal["full", "half", "quarter"] = Field(default="half", description="AE 原生预览渲染分辨率，默认半分辨率。")

    @model_validator(mode="after")
    def choose_times(self) -> "AeCaptureFrameArgs":
        if self.time_seconds is not None and self.times_seconds is not None:
            raise ValueError("请在 time_seconds 和 times_seconds 中选择一项。")
        return self


class AeExportCompositionArgs(AeReadProjectArgs):
    comp_id: CompId | None = Field(default=None, description="目标合成 ID，省略时使用活动合成。")
    output_path: str = Field(pattern=r"\S", description="尚不存在的 .mp4 文件绝对路径。")
    output_template: str | None = Field(default=None, pattern=r"\S", description="AE 已安装的 H.264 输出模块模板名称，默认优先使用 15 Mbps。")
    render_template: str | None = Field(default=None, pattern=r"\S", description="AE 已安装的渲染设置模板名称。")
    render_settings: dict[str, str | int | Finite | bool] | None = Field(default=None, description="覆盖 AE 原生渲染设置，使用 AE 可写的英文设置名。")
    output_settings: dict[str, str | int | Finite | bool] | None = Field(default=None, description="覆盖 AE 原生输出模块可写设置，编码器参数由 output_template 指定。")
    export_range: Literal["entire", "work_area"] = "entire"


# FastAPI 响应模型

# AE 工程详情 `compositions` 中的单个合成，包含画布信息和图层列表。
class Composition(TypedDict):
    comp_id: int
    name: str
    width: int
    height: int
    pixel_aspect: float
    duration_seconds: float
    frame_rate: float
    layer_count: int
    display_start_seconds: float
    drop_frame: bool
    parent_comp_ids: list[int] | None
    layers: list[Layer]
