"""素材放置、分析和画面属性模型。"""

from typing import Annotated, Literal, TypedDict
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, HttpUrl, JsonValue, StringConstraints, model_validator

from .layout import LayoutIdReference, LayoutReference
from .pr_project import ProjectArgs, ProjectEditArgs
from .script import ScriptPlacementArgs


# 输入模型

# PR 素材放置参数中可指定的画面坐标。
class Position(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    x: float = Field(description="归一化 X（0 左 ~ 1 右）")
    y: float = Field(description="归一化 Y（0 上 ~ 1 下）")


# PR 工具共用的序列定位参数，可沿用当前工作间的序列。
class ElementTargetArgs(ProjectArgs):
    sequence_id: str | None = Field(default=None, pattern=r"\S", description="序列 ID（默认活动序列）")


# PR 画面放置和片段属性编辑共用的画面参数，可引用脚本布局区域。
class ElementArgs(ElementTargetArgs, ProjectEditArgs):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    position: Position | None = Field(default=None, description="锚点位置（中心 0.5, 0.5）")
    scale_percent: float | None = Field(default=None, gt=0, le=1000, description="等比缩放百分比（100 原始）")
    layout: LayoutReference | None = Field(default=None, description="按矩形区域居中适配（替代 position/scale_percent）")
    rotation_degrees: float | None = Field(default=None, description="旋转度数")
    opacity_percent: float | None = Field(default=None, ge=0, le=100, description="不透明度（0–100）")

    @model_validator(mode="after")
    def check_layout(self) -> "ElementArgs":
        if self.layout is not None and (self.position is not None or self.scale_percent is not None):
            raise ValueError("layout 会自动计算位置与缩放，请省略 position 和 scale_percent。")
        return self


# PR 图片和视频放置工具共用的轨道和时间定位参数。
class PlacementArgs(ElementArgs, ScriptPlacementArgs):
    video_track: int = Field(default=1, ge=1, description="视频轨（1 起）")
    placement_seconds: float | None = Field(default=None, ge=0, description="序列放置秒数（默认播放头）")
    layout: LayoutReference | LayoutIdReference | None = Field(
        default=None, description="按矩形区域居中适配（替代 position/scale_percent；有顶层 script_item_id 时只需 layout_id）",
    )


# `place_image` 的参数，用于把静态素材放到 PR 序列上。
class PlaceImageArgs(PlacementArgs):
    media_path: str = Field(pattern=r"\S", description="图片绝对路径")
    duration_seconds: float = Field(default=3, gt=0, description="显示秒数")


# `place_video` 的参数，用于放置视频并指定素材入点和时长。
class PlaceVideoArgs(PlacementArgs):
    media_path: str = Field(pattern=r"\S", description="视频绝对路径")
    start_seconds: float | None = Field(default=None, ge=0, description="素材截取入点秒数")
    duration_seconds: float | None = Field(default=None, gt=0, description="保留时长秒数")
    audio_track: int = Field(default=1, ge=1, description="音频轨（1 起）")


# `place_audio` 的参数，用于在音轨上放置音频。
class PlaceAudioArgs(ElementTargetArgs, ProjectEditArgs, ScriptPlacementArgs):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    media_path: str = Field(pattern=r"\S", description="音频绝对路径")
    audio_track: int = Field(default=1, ge=1, description="音频轨（1 起）")
    placement_seconds: float | None = Field(default=None, ge=0, description="序列放置秒数（默认播放头）")
    start_seconds: float | None = Field(default=None, ge=0, description="素材截取入点秒数")
    duration_seconds: float | None = Field(default=None, gt=0, description="保留时长秒数")


# `analyze_audio` 的参数，用于读取素材的节拍和起音分析。
class AnalyzeAudioArgs(ProjectArgs):
    media_path: str | None = Field(default=None, pattern=r"\S", description="本地音频路径。未登记时会加入当前工程的素材目录。")
    element_id: str | None = Field(default=None, pattern=r"\S", description="已经登记的素材元素 ID。")
    force: bool = Field(default=False, description="重新计算 BPM、节拍和起音点，并覆盖已有描述与分析数据。默认直接返回已有记录。")

    @model_validator(mode="after")
    def choose_source(self) -> "AnalyzeAudioArgs":
        if (self.media_path is None) == (self.element_id is None):
            raise ValueError("请提供 media_path 或 element_id 中的一项。")
        return self


# `download_media` 和下载登录重试使用的素材来源及下载选项。
class DownloadMediaArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: HttpUrl | None = Field(default=None, description="图片、视频或受支持网站的 HTTP(S) 页面链接。")
    kind: Literal["auto", "image", "video"] = Field(default="auto", description="预计的素材类型，匹配失败会尝试另一种。")
    request_cookies: bool = Field(default=False, description="在本机工作间请求用户补交此网站的 Cookie。")
    request_id: UUID | None = Field(default=None, description="登录补交请求 ID，用于查询状态及最终下载结果。")

    @model_validator(mode="after")
    def choose_request(self) -> "DownloadMediaArgs":
        if (self.url is None) == (self.request_id is None):
            raise ValueError("请提供 url 或 request_id 中的一项。")
        if self.request_id is not None and (self.kind != "auto" or self.request_cookies):
            raise ValueError("查询 request_id 时无需设置其他参数。")
        return self


MediaPath = Annotated[str, StringConstraints(pattern=r"\S")]


class TrackingRegion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class TrackVideoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    media_path: MediaPath = Field(validation_alias=AliasChoices("media_path", "video_path"), description="原视频绝对路径")
    start_frame: int = Field(default=0, ge=0, validation_alias=AliasChoices("start_frame", "initial_frame", "anchor_frame"), description="锚点帧（0 起）")
    end_frame: int | None = Field(default=None, gt=0, description="后向搜索上限帧（不含）")
    region: TrackingRegion = Field(description="锚点帧目标像素矩形（左上角 x/y）")
    tracking_method: Literal["auto", "checker_grid"] = Field(default="auto", description="auto 一般追踪；checker_grid 固定彩色棋盘格")
    analyze_visibility: bool = Field(default=False, description="分析逐帧可见面积、轮廓与边界增减")
    visibility_region: TrackingRegion | None = Field(default=None, description="可见性分析的固定像素范围")
    bidirectional: bool = Field(default=True, description="true 双向追踪，false 仅向后")
    max_missing_frames: int = Field(default=2, ge=0, le=30, description="允许连续丢失帧数")
    fit_curves: bool = Field(default=False, description="是否返回 AE 参考拟合关键帧与曲线")

    @model_validator(mode="after")
    def check_range(self) -> "TrackVideoArgs":
        if self.end_frame is not None and self.end_frame <= self.start_frame:
            raise ValueError("end_frame 必须大于 start_frame。")
        if self.visibility_region is not None and not self.analyze_visibility:
            raise ValueError("visibility_region 需要 analyze_visibility=true。")
        return self


# `analyze_media` 的参数，用于指定素材和所需预览或分析选项。
class AnalyzeMediaArgs(ProjectArgs):
    media_path: MediaPath | None = Field(default=None, description="单个本地素材绝对路径")
    media_paths: list[MediaPath] | None = Field(default=None, min_length=1, max_length=16, description="多张本地图片路径（返回编号拼图）")
    image_max_dimension: int | None = Field(default=None, ge=128, le=4096, description="预览最长边（默认单图 1024/拼图 1280）")
    image_quality: int | None = Field(default=None, ge=1, le=100, description="JPEG 质量（省略输出 PNG）")
    video_resolution: int | None = Field(default=None, ge=64, le=4096, description="视频预览最长边（默认 640）")
    start_frame: int | None = Field(default=None, ge=0, description="视频起始帧（0 起，含）")
    end_frame: int | None = Field(default=None, gt=0, description="视频结束帧（不含）")
    analyze_audio: bool | None = Field(default=None, description="是否分析视频音轨（默认开启）")
    force: bool = Field(default=False, description="重新计算音频分析")

    @model_validator(mode="after")
    def choose_paths(self) -> "AnalyzeMediaArgs":
        if (self.media_path is None) == (self.media_paths is None):
            raise ValueError("请提供 media_path 或 media_paths 中的一项。")
        if self.end_frame is not None and self.end_frame <= (self.start_frame or 0):
            raise ValueError("end_frame 必须大于 start_frame。")
        return self


AssetDescription = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


# 登记素材及放置原生元素时共用的来源和说明。
class ElementMetadata(BaseModel):
    analyze: AssetDescription = Field(description="素材内容自然语言分析或备注")
    source: AssetDescription = Field(description="素材实际来源")
    analysis_data: dict[str, JsonValue] | None = Field(default=None, description="结构化分析数据")


# `register_element` 的参数，用于登记素材及其分析信息。
class RegisterElementArgs(ProjectArgs, ElementMetadata):
    path: str | None = Field(default=None, pattern=r"\S", description="本地素材绝对路径（按路径去重）")
    element_id: str | None = Field(default=None, pattern=r"\S", description="已有素材 ID（用于更新）")
    kind: AssetDescription | None = Field(default=None, description="素材类型（如 image/video/audio）")
    source_size_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1, description="字节大小")
    source_width: int | None = Field(default=None, ge=1, le=2**63 - 1, description="原始像素宽")
    source_height: int | None = Field(default=None, ge=1, le=2**63 - 1, description="原始像素高")

    @model_validator(mode="after")
    def choose_element(self) -> "RegisterElementArgs":
        if (self.path is None) == (self.element_id is None):
            raise ValueError("请提供 path 或 element_id 中的一项。")
        return self


# PR 原生元素放置工具共用的工程、序列、时间和素材描述。
class NativePlacementTimeArgs(ScriptPlacementArgs):
    placement_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False, description="放置秒数")
    duration_seconds: float | None = Field(default=None, gt=0, allow_inf_nan=False, description="持续秒数")

    @model_validator(mode="after")
    def require_time(self) -> "NativePlacementTimeArgs":
        if self.script_item_id is None and (self.placement_seconds is None or self.duration_seconds is None):
            raise ValueError("请指定 script_item_id，或同时提供 placement_seconds 和 duration_seconds。")
        return self


class NativePlacementArgs(ElementTargetArgs, ProjectEditArgs, ElementMetadata, NativePlacementTimeArgs):
    pass


# PR 原生文字等视频轨元素共用的放置参数。
class NativeVideoPlacementArgs(NativePlacementArgs):
    video_track: int = Field(default=1, ge=1, description="视频轨（1 起）")
    position: Position | None = Field(default=None, description="归一化画面坐标（默认中心）")


# `PlaceTextArgs` 中用于限制文字布局的画面区域。
class TextFitBox(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    width_percent: float | None = Field(default=None, gt=0, le=100, description="文字最多占序列宽度的百分比。")
    height_percent: float | None = Field(default=None, gt=0, le=100, description="文字最多占序列高度的百分比。")

    @model_validator(mode="after")
    def require_dimension(self) -> "TextFitBox":
        if self.width_percent is None and self.height_percent is None:
            raise ValueError("请指定 width_percent 或 height_percent。")
        return self


# `place_text` 的参数，描述原生文字的内容、样式和布局。
class PlaceTextArgs(NativeVideoPlacementArgs):
    text: AssetDescription = Field(description="文字内容")
    name: AssetDescription = Field(default="Graphic", description="片段名称")
    font_family: AssetDescription | None = Field(default=None, description="字体 PostScript 名称")
    font_size: float | None = Field(default=None, ge=1, allow_inf_nan=False, description="原生字号（默认 72）")
    fit_box: TextFitBox | None = Field(default=None, description="按序列宽高百分比估算字号")
    layout: LayoutReference | LayoutIdReference | None = Field(
        default=None, description="按矩形区域居中并估算字号（替代 position/font_size/fit_box）",
    )
    scale_percent: float | None = Field(default=None, gt=0, le=4000, description="等比缩放百分比")
    rotation_degrees: float | None = Field(default=None, ge=-32768, le=32767, description="旋转度数")
    opacity_percent: float | None = Field(default=None, ge=0, le=100, description="不透明度（0–100）")

    @model_validator(mode="after")
    def choose_size(self) -> "PlaceTextArgs":
        if self.layout is not None and any(value is not None for value in (self.position, self.font_size, self.fit_box)):
            raise ValueError("layout 会自动计算文字位置与字号，请省略 position、font_size 和 fit_box。")
        if self.font_size is not None and self.fit_box is not None:
            raise ValueError("请在 font_size 和 fit_box 中选择一项。")
        return self


# `place_subtitle` 的参数，用于向 PR 序列放置字幕。
class PlaceSubtitleArgs(NativePlacementArgs):
    text: AssetDescription = Field(description="原生字幕轨上的文字。")
    font_family: AssetDescription | None = Field(default=None, description="可选字体族。")
    font_size: float | None = Field(default=None, gt=0, allow_inf_nan=False, description="可选字幕字号。")


# `place_adjustment_layer` 的参数，用于在指定时间范围放置调整图层。
class PlaceAdjustmentLayerArgs(ElementTargetArgs, ProjectEditArgs, ElementMetadata, NativePlacementTimeArgs):
    video_track: int = Field(default=1, ge=1, description="视频轨编号，从 1 开始。")
    project_item_id: str | None = Field(default=None, pattern=r"\S", description="可选。指定已有原生调整图层的 Premiere 素材项 ID。")


# FastAPI 响应模型

# 工程详情素材中的分析结果，供前端显示节拍和起音。
class ElementAnalysis(TypedDict, total=False):
    __pydantic_config__ = ConfigDict(extra="allow")

    beat_times_seconds: list[float]
    onset_times_seconds: list[float]


# PR 和 AE 工程详情共用的素材信息，附带关联工程及素材箱或文件夹。
class ProjectElement(TypedDict):
    element_id: str
    path: str | None
    path_key: str | None
    kind: str
    source_size_bytes: int | None
    source_width: int | None
    source_height: int | None
    source: str | None
    analyze: str | None
    analysis_data: ElementAnalysis | None
    created_at: str
    project_ids: list[str]
    pr_project_ids: list[str]
    ae_project_ids: list[str]
    ae_projects: dict[str, list[int]]
    bin_ids_by_project: dict[str, list[str | None]]


# PR 工程详情中的素材，同时提供它在该工程中的片段 ID。
class PremiereElement(ProjectElement):
    clip_ids: list[str]


__all__ = [
    "AnalyzeAudioArgs",
    "AnalyzeMediaArgs",
    "DownloadMediaArgs",
    "ElementArgs",
    "ElementTargetArgs",
    "NativePlacementArgs",
    "PlaceAdjustmentLayerArgs",
    "PlaceAudioArgs",
    "PlaceImageArgs",
    "PlaceSubtitleArgs",
    "PlaceTextArgs",
    "PlaceVideoArgs",
    "PlacementArgs",
    "Position",
    "RegisterElementArgs",
]
