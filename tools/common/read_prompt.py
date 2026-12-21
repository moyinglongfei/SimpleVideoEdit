from database.repositories import prompts
from model.preference import ReadPromptArgs

NAME = "read_prompt"
DESCRIPTION = (
    "查询提示词与制作方法。无参数返回可用的提示词、预设名称和 ID 以及当前预设 ID。"
    "传 prompt_id 读取单个提示词正文；传 prompt_preset_id 按顺序读取预设中的全部提示词。"
    "需要切换当前偏好的预设时，传 prompt_preset_id 和 activate=true，返回新预设内容供当前会话参考，"
    "下次 MCP 连接时自动使用该预设。仅了解某个制作方法时直接读取即可。"
)
INPUT_MODEL = ReadPromptArgs


def describe(catalog: dict) -> str:
    methods = "；".join(f'{item["name"]} (prompt_id={item["prompt_id"]})' for item in catalog["prompts"])
    presets = "；".join(f'{item["name"]} (prompt_preset_id={item["prompt_preset_id"]})' for item in catalog["presets"])
    return (f"{DESCRIPTION}\n可用提示词：{methods or '暂无'}。"
            f"\n可用预设：{presets or '暂无'}。\n当前预设 ID：{catalog['prompt_preset_id']}。")


def execute(args: ReadPromptArgs) -> dict:
    if args.prompt_id is not None:
        return prompts.read_prompt(args.prompt_id)
    if args.prompt_preset_id is not None:
        return prompts.read_preset(args.prompt_preset_id, activate=args.activate)
    return prompts.prompt_catalog()
