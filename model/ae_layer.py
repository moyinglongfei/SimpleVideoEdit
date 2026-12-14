from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from .ae_project import CompId, SwitchCompositionArgs

Finite = Annotated[float, Field(allow_inf_nan=False)]
LayerTime = Annotated[float, Field(ge=-10800, le=10800, allow_inf_nan=False)]
Opacity = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Vector = Annotated[list[Finite], Field(min_length=2, max_length=3)]
NonnegativeSeconds = Annotated[float, Field(ge=0, le=10800, allow_inf_nan=False)]
PositiveSeconds = Annotated[float, Field(gt=0, le=10800, allow_inf_nan=False)]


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
    start_seconds: NonnegativeSeconds = Field(default=0, description="从合成起点算起的放置时间。")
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
            raise ValueError("目标合成须与源合成不同，合成内调整顺序时用 ae_update_layer。")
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
    audio_enabled: bool | None = None
    locked: bool | None = None
    solo: bool | None = None
    shy: bool | None = None
    parent_layer_id: CompId | None = Field(default=None, description="同一合成内的父图层 ID，显式传 null 时解除父子关系。")
    text: str | None = Field(default=None, description="原生文字层的新文字内容。")
    transform: LayerTransformArgs | None = None

    @model_validator(mode="after")
    def check_time_span(self) -> "UpdateLayerArgs":
        if self.in_point_seconds is not None and self.out_point_seconds is not None:
            if self.out_point_seconds <= self.in_point_seconds:
                raise ValueError("出点必须晚于入点。")
        return self
