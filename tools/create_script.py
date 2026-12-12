from model.script import CreateScriptArgs
from service.script import create_script

NAME = "premiere_create_script"
DESCRIPTION = (
    "在当前工作间的工程中登记脚本并设为当前脚本，之后按脚本剪辑。提交脚本名称和有序章节。"
    "每章提供名称和按顺序排列的 items。每个条目提供文字或制作说明、类型和持续秒数，可引用多条音频或其他素材。"
    "间隔用独立条目标注时长。只有快速字幕可省略时长，由程序估算。"
    "程序从零开始累加条目时长，换章时继续累加。"
)
INPUT_MODEL = CreateScriptArgs
execute = create_script
