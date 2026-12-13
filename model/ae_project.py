from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

AepPath = Annotated[str, StringConstraints(pattern=r"\S")]
CompId = Annotated[int, Field(gt=0, le=2**31 - 1)]


class AfterEffectsAppArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ReadProjectArgs(AfterEffectsAppArgs):
    project_id: AepPath | None = Field(default=None, description="已登记的 AE 工程 ID。")
    project_path: AepPath | None = Field(default=None, description="可选。核对当前打开的 .aep 工程绝对路径。")

    @model_validator(mode="after")
    def choose_target(self) -> "ReadProjectArgs":
        if self.project_id is not None and self.project_path is not None:
            raise ValueError("请在 project_id 和 project_path 中选择一项。")
        return self


class CreateProjectArgs(AfterEffectsAppArgs):
    project_name: AepPath | None = Field(default=None, description="工程名。默认创建 projects/工程名/工程名.aep。")
    project_path: AepPath | None = Field(default=None, description="可选的 .aep 绝对路径，位于 projects 或其直接子目录。")

    @model_validator(mode="after")
    def choose_destination(self) -> "CreateProjectArgs":
        if (self.project_name is None) == (self.project_path is None):
            raise ValueError("请提供 project_name 或 project_path 中的一项。")
        return self


class ProjectFileArgs(ReadProjectArgs):
    project_path: AepPath | None = Field(default=None, description="目标 .aep 工程的绝对路径。")

    @model_validator(mode="after")
    def require_target(self) -> "ProjectFileArgs":
        if self.project_id is None and self.project_path is None:
            raise ValueError("请提供 project_id 或 project_path 中的一项。")
        return self


class SwitchCompositionArgs(ReadProjectArgs):
    comp_id: CompId = Field(description="目标合成 ID，可从 ae_read_project 获取。")


class StartAfterEffectsArgs(AfterEffectsAppArgs):
    executable_path: AepPath | None = Field(default=None, description="自定义安装时可提供 AfterFX.exe 的绝对路径。")


class UpdateProjectArgs(ReadProjectArgs):
    save_as: AepPath | None = Field(default=None, description="另存为 projects 下的新 .aep；省略时保存到当前路径。")
    bits_per_channel: Literal[8, 16, 32] | None = Field(default=None, description="可选的新工程色深。")
