from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ae_project import CompId
from .script import RequiredText


Coordinate = Annotated[float, Field(allow_inf_nan=False)]
Vertex = Annotated[tuple[Coordinate, Coordinate], Field(strict=False)]


class LayoutRegion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    layout_id: RequiredText | None = Field(default=None, description="编辑已有区域时传原 layout_id，新建时省略。")
    name: RequiredText = Field(description="区域名称。")
    vertices: list[Vertex] = Field(min_length=3, description="沿边界顺序排列的 [x, y] 像素坐标，从画布左上角计。")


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


class ReadScriptItemLayoutArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    script_item_id: RequiredText = Field(description="当前工作间 PR 或 AE 工程的脚本条目 ID。")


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


class LayoutReference(ReadScriptItemLayoutArgs):
    layout_id: RequiredText = Field(description="脚本条目 scene_layout.layouts 中的区域 ID。")
