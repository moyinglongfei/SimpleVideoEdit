from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

# 输入模型

AepPath = Annotated[str, StringConstraints(pattern=r"\S")]
CompId = Annotated[int, Field(gt=0, le=2**31 - 1)]


# AE 工具的严格校验基类，`ae_quit_app`、`list_projects` 和 `list_eases` 也用它接收空参数。
class AfterEffectsAppArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# 供 `ae_read_project`、`ae_save_project` 和 `ae_close_project` 定位工作间绑定的 AE 工程。
class AeReadProjectArgs(AfterEffectsAppArgs):
    project_id: AepPath | None = Field(default=None, description="已登记的 AE 工程 ID。默认使用当前工作间的 AE 工程。")
    project_path: AepPath | None = Field(default=None, description="可选。核对当前打开的 .aep 工程绝对路径。")

    @model_validator(mode="after")
    def choose_target(self) -> "AeReadProjectArgs":
        if self.project_id is not None and self.project_path is not None:
            raise ValueError("请在 project_id 和 project_path 中选择一项。")
        return self


# `ae_create_project` 的参数，指定新工程名或保存路径。
class AeCreateProjectArgs(AfterEffectsAppArgs):
    project_name: AepPath | None = Field(default=None, description="工程名。默认创建 projects/工程名/工程名.aep。")
    project_path: AepPath | None = Field(default=None, description="可选的 .aep 绝对路径，位于 projects 或其直接子目录。")
    switch_workspace: bool = Field(default=False, description="保存并登记后，将当前工作间的 AE 工程切换到新工程。")

    @model_validator(mode="after")
    def choose_destination(self) -> "AeCreateProjectArgs":
        if (self.project_name is None) == (self.project_path is None):
            raise ValueError("请提供 project_name 或 project_path 中的一项。")
        return self


# `ae_open_project` 和 `delete_project` 的参数，要求显式给出工程文件路径。
class ProjectFileArgs(AeReadProjectArgs):
    project_path: AepPath | None = Field(default=None, description="目标 .aep 工程的绝对路径。")


# `switch_composition` 的参数，也为图层和预合成工具提供目标合成 ID。
class SwitchCompositionArgs(AeReadProjectArgs):
    comp_id: CompId = Field(description="目标合成 ID，可从 ae_read_project 获取。")


# `ae_start_app` 的参数，可指定 AE 可执行文件。
class StartAfterEffectsArgs(AfterEffectsAppArgs):
    executable_path: AepPath | None = Field(default=None, description="自定义安装时可提供 AfterFX.exe 的绝对路径。")


# `update_project` 的参数，用于另存工程或修改色深。
class UpdateProjectArgs(AeReadProjectArgs):
    save_as: AepPath | None = Field(default=None, description="另存为 projects 下的新 .aep；省略时保存到当前路径。")
    bits_per_channel: Literal[8, 16, 32] | None = Field(default=None, description="可选的新工程色深。")
