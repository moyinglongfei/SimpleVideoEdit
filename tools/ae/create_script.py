from functools import partial

from model.script import AECreateScriptArgs
from service.script import create_script

NAME = "ae_create_script"
DESCRIPTION = (
    "为当前工作间的 AE 工程登记脚本并设为当前脚本。传入脚本名称、有序章节和条目。"
    "每个条目提供内容、类型、持续秒数，以及该工程中可选的音频和其他素材 ID。"
    "间隔单独列出。快速字幕可省略时长。程序从 0 秒跨章节累加。"
)
INPUT_MODEL = AECreateScriptArgs
execute = partial(create_script, project_type="ae")
