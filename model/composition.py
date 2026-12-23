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
    comp_id: CompId | None = Field(default=None, description="目标合成 ID（默认活动合成）")
    time_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False, description="抓帧秒数（默认播放头）")
    times_seconds: list[Annotated[float, Field(ge=0, allow_inf_nan=False)]] | None = Field(
        default=None, min_length=1, max_length=12, description="多时间点拼图秒数列表",
    )
    resolution: Literal["full", "half", "quarter"] = Field(default="half", description="预览分辨率（默认 half）")

    @model_validator(mode="after")
    def choose_times(self) -> "AeCaptureFrameArgs":
        if self.time_seconds is not None and self.times_seconds is not None:
            raise ValueError("请在 time_seconds 和 times_seconds 中选择一项。")
        return self


class AeExportCompositionArgs(AeReadProjectArgs):
    comp_id: CompId | None = Field(default=None, description="目标合成 ID（默认活动合成）")
    output_path: str = Field(pattern=r"\S", description="尚不存在的输出视频绝对路径（如 .mp4/.mov）")
    output_template: str | None = Field(default=None, pattern=r"\S", description="AE 输出模块模板名（与 output_format 互斥）")
    output_format: str | None = Field(default=None, pattern=r"\S", description="导出格式（如 AfterCodecs .mp4、H.264、QuickTime；省略时查偏好设置，缺模板时自动从种子注册本机支持的格式）")
    render_template: str | None = Field(default=None, pattern=r"\S", description="渲染设置模板名")
    render_settings: dict[str, str | int | Finite | bool] | None = Field(default=None, description="AE 渲染设置覆写（英文名）")
    output_settings: dict[str, str | int | Finite | bool] | None = Field(default=None, description="AE 输出模块设置覆写")
    export_range: Literal["entire", "work_area"] = Field(default="entire", description="导出范围：entire（整条合成）或 work_area（工作区）")
    start_seconds: NonnegativeSeconds | None = Field(default=None, description="自定义导出起点秒数（默认 0）")
    end_seconds: float | None = Field(default=None, gt=0, allow_inf_nan=False, description="自定义导出终点秒数（默认合成末尾）")

    @model_validator(mode="after")
    def check_template_conflict(self) -> "AeExportCompositionArgs":
        if self.output_template is not None and self.output_format is not None:
            raise ValueError("请在 output_template 和 output_format 中选择一项。")
        has_custom_span = self.start_seconds is not None or self.end_seconds is not None
        if has_custom_span and self.export_range == "work_area":
            raise ValueError("自定义 start_seconds/end_seconds 与 export_range='work_area' 不能同时指定。")
        if self.start_seconds is not None and self.end_seconds is not None and self.end_seconds <= self.start_seconds:
            raise ValueError("end_seconds 必须大于 start_seconds。")
        return self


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
