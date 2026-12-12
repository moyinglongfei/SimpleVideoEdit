from model.element import PlaceAudioArgs
from service.element import place_audio

NAME = "premiere_place_audio"
DESCRIPTION = "在当前序列的音频轨放置音频，可分别设置序列放置时间、素材截取入点和时长。"
INPUT_MODEL = PlaceAudioArgs
execute = place_audio
