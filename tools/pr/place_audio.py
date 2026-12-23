from model.pr_element import PlaceAudioArgs
from service.pr import place_audio

NAME = "place_audio"
DESCRIPTION = "在当前序列音频轨放置音频，支持素材入点截取与 script_item_id 定时。"
INPUT_MODEL = PlaceAudioArgs
execute = place_audio
