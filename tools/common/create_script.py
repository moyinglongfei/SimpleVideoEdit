from model.script import CreateScriptArgs
from service.script import create_script

NAME = "create_script"
DESCRIPTION = (
    "为当前工作间绑定的工程登记脚本并设为当前脚本。project_id 可传 PR 工程 ID 或 AE 工程 ID。"
    "提交脚本名称和有序章节，简单动效可以只用一章一条。"
    "每章提供名称和按顺序排列的 items。每个条目提供文字或制作说明、类型和 duration_seconds。"
    "可用 timeline_id 为脚本或单个条目指定 PR 序列或 AE 合成。素材按实际片段或图层的时间范围关联。"
    "间隔用独立条目标注时长。只有快速字幕可省略时长，由程序估算。"
    "程序从零开始累加条目时长，换章时继续累加。"
)
INPUT_MODEL = CreateScriptArgs
execute = create_script
