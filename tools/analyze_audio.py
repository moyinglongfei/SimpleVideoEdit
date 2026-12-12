from model.element import AnalyzeAudioArgs
from service.element.ana import analyze_audio

NAME = "premiere_analyze_audio"
DESCRIPTION = "分析音乐速度、节拍和 Onset（起音点），返回自然语言摘要和从原音频起点计时的数据。可用素材 ID 或音频路径，自动登记新素材并复用已有分析。"
INPUT_MODEL = AnalyzeAudioArgs
execute = analyze_audio
