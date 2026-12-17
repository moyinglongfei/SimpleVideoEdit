"""序列创建、切换和预览模型。"""

from typing import Annotated, Literal, NotRequired, TypedDict

from pydantic import ConfigDict, Field, field_validator, model_validator

from utils.time import FRAME_RATES

from .clip import TrackLocation
from .pr_project import ProjectArgs, ProjectEditArgs


# 输入模型

# `create_sequence` 的参数，描述序列尺寸、帧率和音视频轨道设置。
class CreateSequenceArgs(ProjectEditArgs):
    sequence_name: str = Field(pattern=r"\S", description="新序列的名称。")
    width: int = Field(default=1920, ge=1, le=10240, description="画面宽度，单位为像素。")
    height: int = Field(default=1080, ge=1, le=8192, description="画面高度，单位为像素。")
    frame_rate: float = Field(
        default=30.0,
        allow_inf_nan=False,
        description="每秒帧数。",
        json_schema_extra={"enum": list(FRAME_RATES)},
    )
    video_tracks: int = Field(default=3, ge=1, le=99, description="视频轨道数。")
    audio_tracks: int = Field(default=3, ge=1, le=99, description="标准音频轨道数。")
    audio_sample_rate: Literal[44100, 48000, 96000] = Field(default=48000, description="音频采样率，单位为 Hz。")
    drop_frame: bool = Field(default=False, description="是否使用丢帧时间码，仅支持 29.97 与 59.94 fps。")

    @field_validator("frame_rate")
    @classmethod
    def validate_frame_rate(cls, value: float) -> float:
        """确认帧率有对应的 Premiere 预设参数。"""
        if value not in FRAME_RATES:
            supported = "、".join(map(str, FRAME_RATES))
            raise ValueError(f"帧率须为 {supported} fps 之一。")
        return value

    @model_validator(mode="after")
    def validate_timecode(self) -> "CreateSequenceArgs":
        """核对帧率和丢帧时间码的组合。"""
        if self.drop_frame and self.frame_rate not in (29.97, 59.94):
            raise ValueError("丢帧时间码仅支持 29.97 与 59.94 fps。")
        return self


# `switch_sequence` 的参数，按序列 ID 切换活动序列。
class SwitchSequenceArgs(ProjectArgs):
    sequence_id: str = Field(pattern=r"\S", description="目标序列 ID，可通过 pr_read_project 查询。")


# `pr_capture_frame` 的参数，用于指定序列和待预览的时间点。
class PrCaptureFrameArgs(ProjectArgs):
    sequence_id: str | None = Field(default=None, pattern=r"\S", description="可选，用于核对当前活动序列。")
    time_seconds: float | None = Field(
        default=None, ge=0, allow_inf_nan=False,
        description="从序列起点算起的秒数，取覆盖该时间点的一帧。省略时使用当前播放头。",
    )
    times_seconds: list[Annotated[float, Field(ge=0, allow_inf_nan=False)]] | None = Field(
        default=None, min_length=1, max_length=12,
        description="按此顺序抓取 1 至 12 个时间点。多个时间点会拼成一张带时间标签的 PNG。",
    )

    @model_validator(mode="after")
    def choose_times(self) -> "PrCaptureFrameArgs":
        if self.time_seconds is not None and self.times_seconds is not None:
            raise ValueError("请在 time_seconds 和 times_seconds 中选择一项。")
        return self


# FastAPI 响应模型

# PR 序列详情里的入点、出点、工作区和音频设置。
class SequenceSettings(TypedDict, total=False):
    __pydantic_config__ = ConfigDict(extra="allow")

    zero_ticks: str | int
    in_ticks: str | int
    out_ticks: str | int
    work_area_enabled: bool
    work_area_in_ticks: str | int
    work_area_out_ticks: str | int
    video_display_format: int
    audio_display_format: int
    audio_channel_count: int
    audio_channel_type: int
    audio_sample_rate: int


# PR 序列详情中的单条轨道信息，供前端展示锁定和静音状态。
class SequenceTrack(TypedDict):
    __pydantic_config__ = ConfigDict(extra="allow")

    name: str
    locked: bool
    muted: bool


# PR 序列详情中的转场，包含切点及与之相邻的片段。
class SequenceTransition(TrackLocation):
    __pydantic_config__ = ConfigDict(extra="allow")

    name: str
    transition_id: NotRequired[str]
    match_name: NotRequired[str | None]
    start_ticks: NotRequired[str]
    end_ticks: NotRequired[str]
    cut_ticks: NotRequired[str | None]
    effect_ref: NotRequired[str]
    cut_frame: int | None
    duration_frames: int | None
    left_clip_id: str | None
    right_clip_id: str | None


# PR 工程详情 `sequences` 中的序列，含画布、时基、轨道和转场。
class Sequence(TypedDict):
    sequence_id: str
    name: str | None
    width: int | None
    height: int | None
    timebase: str | None
    settings: SequenceSettings
    tracks: NotRequired[dict[str, SequenceTrack]]
    transitions: NotRequired[dict[str, SequenceTransition]]


__all__ = [
    "PrCaptureFrameArgs",
    "CreateSequenceArgs",
    "SwitchSequenceArgs",
]
