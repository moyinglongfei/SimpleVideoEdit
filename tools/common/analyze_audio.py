from model.pr_element import AnalyzeAudioArgs
from service.element.ana import analyze_audio

NAME = "analyze_audio"
DESCRIPTION = "分析音频速度、节拍与 Onset 起音点（支持素材 ID 或路径，自动登记并复用已有分析）。"
INPUT_MODEL = AnalyzeAudioArgs
execute = analyze_audio
