from typing import Annotated, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


FontName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ReadPreferenceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ReadPromptArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    prompt_preset_id: FontName | None = Field(default=None, description="读取该预设的全部提示词。")
    prompt_id: FontName | None = Field(default=None, description="只读取指定提示词条目。")
    activate: bool = Field(default=False, description="将指定预设设为当前偏好的 MCP 提示词预设，并返回其内容。")

    @model_validator(mode="after")
    def validate_selection(self) -> "ReadPromptArgs":
        if self.prompt_id and self.prompt_preset_id:
            raise ValueError("提示词条目 ID 和预设 ID 只能指定其中一个。")
        if self.activate and not self.prompt_preset_id:
            raise ValueError("切换预设必须指定预设 ID。")
        return self


class PreferenceDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    allowed_fonts: list[FontName] | None = Field(description="允许使用的字体 PostScript 名称。null 表示所有本机字体，空数组表示不允许任何字体。")
    prompt_preset_id: FontName | None = Field(default=None, description="MCP 连接使用的提示词预设 ID，创建时省略采用默认预设，更新时省略沿用原有预设。")
    ae_export_formats: dict[FontName, FontName] | None = Field(
        default=None,
        description="AE 按文件扩展名映射默认导出格式或模板名（如 {'mp4': 'AfterCodecs .mp4', 'mov': '高品质'}）。创建时省略为空，更新时省略沿用原值。",
    )

    @model_validator(mode="after")
    def normalize_export_formats(self) -> "PreferenceDraft":
        if self.ae_export_formats is None:
            return self
        normalized: dict[str, str] = {}
        for raw_ext, target in self.ae_export_formats.items():
            ext = raw_ext.lstrip(".").lower()
            if not ext or any(ch in ext for ch in "/\\:*?\"<>| "):
                raise ValueError(f"无效的导出扩展名：{raw_ext}")
            if ext in normalized:
                raise ValueError(f"重复的导出扩展名：{ext}")
            normalized[ext] = target
        self.ae_export_formats = normalized
        return self


class Preference(TypedDict):
    preference_id: str
    allowed_fonts: list[str] | None
    prompt_preset_id: str
    ae_export_formats: dict[str, str]
    is_current: bool


class PromptEntryDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: FontName
    type: FontName = Field(
        default="system",
        description="提示词挂载类型。system 在连接时挂载；pr/ae 在首次读取对应工程时挂载；其他自定义类型按需用 read_prompt 读取。",
    )
    content: str = Field(min_length=1)


class PromptPresetDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: FontName
    prompt_ids: list[FontName] = Field(description="按拼接顺序引用提示词条目 ID。")

    @model_validator(mode="after")
    def unique_prompts(self) -> "PromptPresetDraft":
        if len(set(self.prompt_ids)) != len(self.prompt_ids):
            raise ValueError("提示词预设不能重复引用同一个条目。")
        return self


class PromptEntry(TypedDict):
    prompt_id: str
    name: str
    type: str
    content: str


class PromptPreset(TypedDict):
    prompt_preset_id: str
    name: str
    prompt_ids: list[str]


class PromptInstructions(TypedDict):
    preference_id: str
    prompt_preset_id: str
    instructions: str
    pr_instructions: str
    ae_instructions: str
