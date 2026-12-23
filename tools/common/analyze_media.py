from model.pr_element import AnalyzeMediaArgs
from service.element import analyze_media

NAME = "analyze_media"
DESCRIPTION = (
    "分析本地图片（多图返回编号拼图）、音频（节拍与起音点）或视频（先用默认 640 预览看全片，再用更高分辨率看关键帧范围，结合 video_understanding.video_path 与音轨分析理解内容）。"
    "预览和拼图仅用于分析，工程中须使用原素材。"
)
INPUT_MODEL = AnalyzeMediaArgs
execute = analyze_media
