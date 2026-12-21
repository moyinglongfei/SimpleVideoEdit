from typing import Annotated, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .ae_project import CompId


# 输入模型及共用坐标类型

RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Coordinate = Annotated[float, Field(allow_inf_nan=False)]
Vertex = Annotated[tuple[Coordinate, Coordinate], Field(strict=False)]


# 保存画面布局时提交的单个区域，已有区域带原 ID。
class LayoutRegion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    layout_id: RequiredText | None = Field(default=None, description="编辑已有区域时传原 layout_id，新建时省略。")
    name: RequiredText = Field(description="区域名称。")
    vertices: list[Vertex] = Field(min_length=3, description="沿边界顺序排列的 [x, y] 像素坐标，从画布左上角计。")


# `PUT .../layout` 的请求体，也是 MCP 布局编辑转换后的保存参数。
class SaveSceneLayoutArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    revision: str = Field(description="从读取布局工具拿到的 revision，用于防止覆盖其他改动。")
    canvas_project_id: RequiredText
    comp_id: CompId | None = None
    sequence_id: RequiredText | None = None
    layouts: list[LayoutRegion] = Field(description="完整、有序的区域列表。未列出的旧区域从该画面移除。")

    @model_validator(mode="after")
    def check_canvas(self) -> "SaveSceneLayoutArgs":
        if (self.comp_id is None) == (self.sequence_id is None):
            raise ValueError("请选择一个 AE 合成或 PR 序列。")
        return self


# `read_script_item_layout` 的参数，用于定位当前工作间里的脚本条目。
class ReadScriptItemLayoutArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    script_item_id: RequiredText = Field(description="当前工作间 PR 或 AE 工程的脚本条目 ID。")


# `edit_script_item_layout` 的参数，携带读取版本和完整区域列表。
class EditScriptItemLayoutArgs(ReadScriptItemLayoutArgs):
    revision: RequiredText = Field(description="read_script_item_layout 返回的 revision。即使条目还没有布局，也先读取一次。")
    layouts: list[LayoutRegion] = Field(description="完整、有序的区域列表。未列出的旧区域从该画面移除，可用空列表清空。")
    sequence_id: RequiredText | None = Field(default=None, description="当前工作间 PR 工程的画布序列 ID。")
    comp_id: CompId | None = Field(default=None, description="当前工作间 AE 工程的画布合成 ID。")

    @model_validator(mode="after")
    def check_canvas(self) -> "EditScriptItemLayoutArgs":
        if self.comp_id is not None and self.sequence_id is not None:
            raise ValueError("请只选择一个 AE 合成或 PR 序列。")
        return self


# 素材放置和 PR 位置关键帧的布局引用，用脚本条目及区域 ID 查找坐标。
class LayoutReference(ReadScriptItemLayoutArgs):
    layout_id: RequiredText = Field(description="脚本条目 scene_layout.layouts 中的区域 ID。")


class LayoutIdReference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    layout_id: RequiredText = Field(description="顶层 script_item_id 对应布局中的区域 ID。")


# FastAPI 响应模型

# 返回单个已保存区域，包含绘制顺序、顶点和计算出的中心坐标。
class LayoutRegionView(TypedDict):
    layout_id: str
    name: str
    layer_order: int
    vertices: list[Vertex]
    vertex_count: int
    center_x: float
    center_y: float


# 布局接口和脚本详情共用的场景布局，包含目标画布和区域列表。
class SceneLayoutView(TypedDict):
    scene_layout_id: str
    project_id: str
    comp_id: int | None
    sequence_id: str | None
    width: int | None
    height: int | None
    layouts: list[LayoutRegionView]


# 读取、保存和恢复布局共用的响应，包含当前版本及撤销和重做状态。
class ScriptItemLayout(TypedDict):
    scene_layout: SceneLayoutView | None
    revision: str
    can_undo: bool
    can_redo: bool
