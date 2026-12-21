from model.pr_element import PlaceAudioArgs
from service.pr import place_audio

NAME = "place_audio"
DESCRIPTION = "在当前序列的音频轨放置音频，可分别设置序列放置时间、素材截取入点和时长。传 script_item_id 使用脚本条目的放置时间和持续时长。"
INPUT_MODEL = PlaceAudioArgs
execute = place_audio
