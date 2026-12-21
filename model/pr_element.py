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

    x: float = Field(description="横向坐标，左侧为 0，右侧为 1。")
    y: float = Field(description="纵向坐标，顶部为 0，底部为 1。")


# PR 工具共用的序列定位参数，可沿用当前工作间的序列。
class ElementTargetArgs(ProjectArgs):
    sequence_id: str | None = Field(default=None, pattern=r"\S", description="用于确认当前激活的序列。")


# PR 画面放置和片段属性编辑共用的画面参数，可引用脚本布局区域。
class ElementArgs(ElementTargetArgs, ProjectEditArgs):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    position: Position | None = Field(default=None, description="画面中的锚点位置，画面中心为 (0.5, 0.5)。")
    scale_percent: float | None = Field(default=None, gt=0, le=1000, description="等比缩放，100 为原始尺寸。")
    layout: LayoutReference | None = Field(
        default=None, description="按脚本条目的矩形区域居中并等比缩放，替代 position 和 scale_percent。",
    )
    rotation_degrees: float | None = Field(default=None, description="旋转角度，单位为度。")
    opacity_percent: float | None = Field(default=None, ge=0, le=100, description="不透明度，100 为完全可见。")

    @model_validator(mode="after")
    def check_layout(self) -> "ElementArgs":
        if self.layout is not None and (self.position is not None or self.scale_percent is not None):
            raise ValueError("layout 会自动计算位置与缩放，请省略 position 和 scale_percent。")
        return self


# PR 图片和视频放置工具共用的轨道和时间定位参数。
class PlacementArgs(ElementArgs, ScriptPlacementArgs):
    video_track: int = Field(default=1, ge=1, description="视频轨编号，从 1 开始。")
    placement_seconds: float | None = Field(default=None, ge=0, description="序列中的放置时间，省略时使用播放头位置。")
    layout: LayoutReference | LayoutIdReference | None = Field(
        default=None, description="按矩形区域居中并等比缩放，替代 position 和 scale_percent。有顶层 script_item_id 时只需 layout_id。",
    )


# `place_image` 的参数，用于把静态素材放到 PR 序列上。
class PlaceImageArgs(PlacementArgs):
    media_path: str = Field(pattern=r"\S", description="本地图片绝对路径。")
    duration_seconds: float = Field(default=3, gt=0, description="图片的显示时长，单位为秒。")


# `place_video` 的参数，用于放置视频并指定素材入点和时长。
class PlaceVideoArgs(PlacementArgs):
    media_path: str = Field(pattern=r"\S", description="本地视频绝对路径。")
    start_seconds: float | None = Field(default=None, ge=0, description="从原素材起点计时的截取入点，省略时使用素材当前的入点。")
    duration_seconds: float | None = Field(default=None, gt=0, description="从截取入点保留的时长，省略时用到素材的可用出点。")
    audio_track: int = Field(default=1, ge=1, description="视频有源音频时使用的音频轨编号，从 1 开始。")


# `place_audio` 的参数，用于在音轨上放置音频。
class PlaceAudioArgs(ElementTargetArgs, ProjectEditArgs, ScriptPlacementArgs):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    media_path: str = Field(pattern=r"\S", description="本地音频绝对路径。")
    audio_track: int = Field(default=1, ge=1, description="音频轨编号，从 1 开始。")
    placement_seconds: float | None = Field(default=None, ge=0, description="序列中的放置时间，省略时使用播放头位置。")
    start_seconds: float | None = Field(default=None, ge=0, description="从原素材起点计时的截取入点，省略时使用素材当前的入点。")
    duration_seconds: float | None = Field(default=None, gt=0, description="从截取入点保留的时长，省略时用到素材的可用出点。")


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
    media_path: MediaPath = Field(validation_alias=AliasChoices("media_path", "video_path"), description="本地原始视频绝对路径。")
    start_frame: int = Field(default=0, ge=0, validation_alias=AliasChoices("start_frame", "initial_frame", "anchor_frame"), description="标记目标的锚点帧，从 0 开始。")
    end_frame: int | None = Field(default=None, gt=0, description="向后搜索的上限帧，不包含该帧，省略时最多搜索到视频结尾。")
    region: TrackingRegion = Field(description="初始帧目标矩形，x/y 为左上角，所有坐标和尺寸均为原视频像素。")
    tracking_method: Literal["auto", "checker_grid"] = Field(default="auto", description="auto 自动选择一般追踪方法；checker_grid 用于固定区域内重复棋盘格的出现、揭示和消失，返回采样格子的可见程度。")
    analyze_visibility: bool = Field(default=False, description="分析可分割元素的逐帧可见面积、轮廓、边界变化和生长/收缩方向。")
    visibility_region: TrackingRegion | None = Field(default=None, description="可选的固定可见性分析范围，覆盖目标完整生长或擦除过程，避免相同颜色的其他元素干扰。")
    bidirectional: bool = Field(default=True, description="向锚点前后追踪，直到目标出现/消失；false 保留仅向后逐帧追踪。")
    max_missing_frames: int = Field(default=2, ge=0, le=30, description="双向追踪时允许临时丢失的连续帧数。")
    fit_curves: bool = Field(default=False, description="默认仅返回逐帧追踪数据。难以自行判断关键节点和缓动时可开启拟合，返回 AE 兼容的参考关键帧与曲线。")

    @model_validator(mode="after")
    def check_range(self) -> "TrackVideoArgs":
        if self.end_frame is not None and self.end_frame <= self.start_frame:
            raise ValueError("end_frame 必须大于 start_frame。")
        if self.visibility_region is not None and not self.analyze_visibility:
            raise ValueError("visibility_region 需要 analyze_visibility=true。")
        return self


# `analyze_media` 的参数，用于指定素材和所需预览或分析选项。
class AnalyzeMediaArgs(ProjectArgs):
    media_path: MediaPath | None = Field(default=None, description="单个本地图片、音频或视频的绝对路径。")
    media_paths: list[MediaPath] | None = Field(default=None, min_length=1, max_length=16, description="按顺序拼接多张本地图片。")
    image_max_dimension: int | None = Field(default=None, ge=128, le=4096, description="图片预览的最长边，默认单张 1024，多张拼图 1280。")
    image_quality: int | None = Field(default=None, ge=1, le=100, description="提供时输出指定质量的 JPEG，省略时输出 PNG。")
    video_resolution: int | None = Field(default=None, ge=64, le=4096, description="视频预览的最长边，默认 640，按比例缩小。")
    start_frame: int | None = Field(default=None, ge=0, description="视频起始帧，从 0 开始，包含该帧。")
    end_frame: int | None = Field(default=None, gt=0, description="视频结束帧，不包含该帧，省略时取到结尾。")
    analyze_audio: bool | None = Field(default=None, description="视频是否分析音轨，默认自动返回 BPM、节拍和起音点。")
    force: bool = Field(default=False, description="音频素材重新计算并覆盖已有分析。")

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
    analyze: AssetDescription = Field(description="根据素材内容写的自然语言分析或制作备注。")
    source: AssetDescription = Field(description="实际来源，例如用户脚本、素材网页或本地素材库。")
    analysis_data: dict[str, JsonValue] | None = Field(default=None, description="可选的结构化分析数据。")


# `register_element` 的参数，用于登记素材及其分析信息。
class RegisterElementArgs(ProjectArgs, ElementMetadata):
    path: str | None = Field(default=None, pattern=r"\S", description="已找到的本地素材文件绝对路径，按规范化路径去重。")
    element_id: str | None = Field(default=None, pattern=r"\S", description="已有素材 ID。用于补写该素材的描述和来源。")
    kind: AssetDescription | None = Field(default=None, description="素材类型，例如 image、video 或 audio。省略时沿用现有类型或按扩展名识别。")
    source_size_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1, description="素材大小，单位为字节。新素材省略时读取文件大小。")
    source_width: int | None = Field(default=None, ge=1, le=2**63 - 1, description="素材原始宽度，单位为像素。")
    source_height: int | None = Field(default=None, ge=1, le=2**63 - 1, description="素材原始高度，单位为像素。")

    @model_validator(mode="after")
    def choose_element(self) -> "RegisterElementArgs":
        if (self.path is None) == (self.element_id is None):
            raise ValueError("请提供 path 或 element_id 中的一项。")
        return self


# PR 原生元素放置工具共用的工程、序列、时间和素材描述。
class NativePlacementTimeArgs(ScriptPlacementArgs):
    placement_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False, description="在序列上的放置时间，单位为秒。")
    duration_seconds: float | None = Field(default=None, gt=0, allow_inf_nan=False, description="显示时长，单位为秒。按序列帧对齐。")

    @model_validator(mode="after")
    def require_time(self) -> "NativePlacementTimeArgs":
        if self.script_item_id is None and (self.placement_seconds is None or self.duration_seconds is None):
            raise ValueError("请指定 script_item_id，或同时提供 placement_seconds 和 duration_seconds。")
        return self


class NativePlacementArgs(ElementTargetArgs, ProjectEditArgs, ElementMetadata, NativePlacementTimeArgs):
    pass


# PR 原生文字等视频轨元素共用的放置参数。
class NativeVideoPlacementArgs(NativePlacementArgs):
    video_track: int = Field(default=1, ge=1, description="视频轨编号，从 1 开始。")
    position: Position | None = Field(default=None, description="归一化的画面坐标。省略时使用序列中心。")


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
    text: AssetDescription = Field(description="原生文字图层的文字。")
    name: AssetDescription = Field(default="Graphic", description="时间轴片段名称。")
    font_family: AssetDescription | None = Field(default=None, description="可选字体名称，可使用已安装字体的 PostScript 名称。")
    font_size: float | None = Field(default=None, ge=1, allow_inf_nan=False, description="直接设置 Premiere 原生字号，未指定字号或区域时使用 72。")
    fit_box: TextFitBox | None = Field(default=None, description="按序列画面的宽高百分比估算字号，保留原有换行。")
    layout: LayoutReference | LayoutIdReference | None = Field(
        default=None, description="按矩形区域居中文字并估算字号，替代 position、font_size 和 fit_box。有顶层 script_item_id 时只需 layout_id。",
    )
    scale_percent: float | None = Field(default=None, gt=0, le=4000, description="文字图层的等比缩放，100 为原始视觉大小。")
    rotation_degrees: float | None = Field(default=None, ge=-32768, le=32767, description="文字图层的旋转角度，单位为度。")
    opacity_percent: float | None = Field(default=None, ge=0, le=100, description="文字图层的不透明度，100 为完全可见。")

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
