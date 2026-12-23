from database.repositories import prompts
from model.preference import ReadPromptArgs

NAME = "read_prompt"
DESCRIPTION = "查询或切换提示词。无参列目录；传 prompt_id 读单条；传 prompt_preset_id 读整套预设（加 activate=true 切换当前偏好预设并刷新会话宿主提示）。"
INPUT_MODEL = ReadPromptArgs


def describe(catalog: dict) -> str:
    methods = "；".join(
        f'{item["name"]} (prompt_id={item["prompt_id"]}, type={item.get("type", "system")})'
        for item in catalog["prompts"]
    )
    presets = "；".join(f'{item["name"]} (prompt_preset_id={item["prompt_preset_id"]})' for item in catalog["presets"])
    return (f"{DESCRIPTION}\n可用提示词：{methods or '暂无'}。"
            f"\n可用预设：{presets or '暂无'}。\n当前预设 ID：{catalog['prompt_preset_id']}。")


def execute(args: ReadPromptArgs) -> dict:
    if args.prompt_id is not None:
        return prompts.read_prompt(args.prompt_id)
    if args.prompt_preset_id is not None:
        return prompts.read_preset(args.prompt_preset_id, activate=args.activate)
    return prompts.prompt_catalog()
