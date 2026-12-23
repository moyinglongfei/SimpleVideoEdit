from model.script import CreateScriptArgs
from service.script import create_script

NAME = "create_script"
DESCRIPTION = "为工作间 PR/AE 工程登记脚本并设为当前脚本。按章节和顺序条目从零累加时长（仅快速字幕可省略 duration_seconds；间隔用独立条目）；可用 timeline_id 指定目标序列或合成。"
INPUT_MODEL = CreateScriptArgs
execute = create_script
