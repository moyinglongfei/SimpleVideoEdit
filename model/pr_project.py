"""工程管理和版本校验模型。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


# 输入模型

# 工作间内 PR 工具共用的工程定位参数，`pr_close_project` 也直接使用。
class ProjectArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_id: str | None = Field(default=None, pattern=r"\S", description="可选。用于确认当前工作间仍关联此工程。")


# PR 工程编辑参数的基类，供工具调度识别需要检查工程版本的操作。
class ProjectEditArgs(ProjectArgs):
    pass


# `pr_create_project` 的参数，用于指定新工程位置及是否切换工作间。
class PrCreateProjectArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_name: str | None = Field(default=None, pattern=r"\S", description="工程名。默认生成 projects/工程名/工程名.prproj。")
    project_path: str | None = Field(default=None, pattern=r"\S", description="可选的绝对路径，须位于 projects 或其直接子目录。")
    switch_workspace: bool = Field(default=False, description="保存并登记后，将当前工作间切换到新工程。")

    @model_validator(mode="after")
    def choose_destination(self) -> "PrCreateProjectArgs":
        """校验工程名和目标路径恰好提供一项。"""
        if (self.project_name is None) == (self.project_path is None):
            raise ValueError("请提供 project_name 或 project_path 中的一项。")
        return self


# `pr_read_project` 的参数，用于读取当前编辑状态或完整工程上下文。
class PrReadProjectArgs(ProjectArgs):
    project_path: str | None = Field(default=None, pattern=r"\S", description="可选。用于核对当前工作间关联的 .prproj 绝对路径。")
    full_context: bool = Field(default=False, description="需要重新取得完整工程上下文时设为 true。")


# `switch_project` 的参数，用工程 ID 或路径选择已登记的工程。
class SwitchProjectArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_id: str | None = Field(default=None, pattern=r"\S", description="已登记的目标工程 ID。")
    project_path: str | None = Field(default=None, pattern=r"\S", description="目标 .prproj 文件的绝对路径。")

    @model_validator(mode="after")
    def choose_project(self) -> "SwitchProjectArgs":
        if (self.project_id is None) == (self.project_path is None):
            raise ValueError("请提供 project_id 或 project_path 中的一项。")
        return self


# `pr_save_project` 的参数，沿用工程编辑时的定位和版本检查。
class SaveProjectArgs(ProjectEditArgs):
    pass


# `export_sequence` 的参数，描述目标序列、导出范围和预设。
class ExportSequenceArgs(ProjectArgs):
    sequence_id: str | None = Field(default=None, pattern=r"\S", description="目标序列 ID，省略时导出活动序列。")
    output_path: str = Field(pattern=r"\S", description="输出文件绝对路径，扩展名须与预设匹配，目标须尚未存在。")
    preset_path: str = Field(pattern=r"\S", description="Adobe 导出预设的 .epr 文件绝对路径。")
    export_range: Literal["entire", "in_to_out", "work_area"] = Field(
        default="entire", description="导出整条序列、入点至出点或工作区域。",
    )


# `pr_open_project` 的参数，用于选择要打开并登记的 PR 工程。
class OpenProjectArgs(ProjectArgs):
    project_path: str | None = Field(default=None, pattern=r"\S", description="目标 .prproj 绝对路径。两项均省略时打开当前工作间工程。")

    @model_validator(mode="after")
    def check_target(self) -> "OpenProjectArgs":
        if self.project_id is not None and self.project_path is not None:
            raise ValueError("请只提供 project_id 或 project_path 中的一项。")
        return self


# `pr_start_app` 和 `pr_quit_app` 共用的应用控制参数。
class PremiereAppArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# `restart_app` 的参数，用于重启 PR 并指定可选启动设置。
class RestartPremiereArgs(PremiereAppArgs):
    reopen_project: bool = Field(default=True, description="重启后重新打开退出前活动的工程。")


AssetType = Literal["image", "video", "audio", "subtitle", "graphic", "project", "other"]
BinName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^/\\]+$")]
BinPath = Annotated[list[BinName], Field(max_length=32)]


# `OrganizeAssetsArgs` 中单个素材的来源路径及目标素材箱层级。
class AssetPlacement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    source_path: str = Field(pattern=r"\S", description="素材的绝对路径。")
    bin_path: BinPath = Field(description="从项目面板根目录开始的素材箱层级，空列表表示根目录。")


# `organize_assets` 的参数，用于按类型或指定路径整理 PR 素材箱。
class OrganizeAssetsArgs(ProjectEditArgs):
    organize_existing: bool = Field(default=True, description="按类型整理已导入的项目素材。")
    bins_by_type: dict[AssetType, BinPath] = Field(default_factory=dict, description="覆盖指定类型的默认素材箱路径。")
    placements: list[AssetPlacement] = Field(default_factory=list, description="为指定素材设置位置，尚未导入时导入到目标箱。")

__all__ = [
    "AssetPlacement",
    "AssetType",
    "BinName",
    "BinPath",
    "PrCreateProjectArgs",
    "ExportSequenceArgs",
    "OpenProjectArgs",
    "OrganizeAssetsArgs",
    "PremiereAppArgs",
    "ProjectArgs",
    "ProjectEditArgs",
    "PrReadProjectArgs",
    "RestartPremiereArgs",
    "SaveProjectArgs",
    "SwitchProjectArgs",
]
