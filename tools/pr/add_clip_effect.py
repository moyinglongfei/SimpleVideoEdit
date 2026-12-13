from model.effect import AddClipEffectArgs
from service.pr.effect import add_clip_effect

NAME = "premiere_add_clip_effect"
DESCRIPTION = "给指定视频或音频片段添加 Premiere 效果，返回新增组件的索引和名称。"
INPUT_MODEL = AddClipEffectArgs
execute = add_clip_effect
