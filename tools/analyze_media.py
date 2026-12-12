from model.element import AnalyzeMediaArgs
from service.element import analyze_media

NAME = "premiere_analyze_media"
DESCRIPTION = (
    "按本地路径自动分析图片、音频或视频。多张图片用 media_paths 返回编号拼图。"
    "音频返回节拍和起音点。视频分析要求能理解视频的多模态模型，可传 start_frame、end_frame 和 video_resolution。"
    "先用默认 640 长边的预览看全片，再用更高分辨率查看关键帧范围。"
    "用返回的 video_understanding.video_path 调用视频理解工具，再结合音轨分析 JSON 判断画面和声音。"
    "拼图和 preview.path 仅用于分析。剪辑时把 source_path 对应的原始视频或各张原图分别导入 PR。"
)
INPUT_MODEL = AnalyzeMediaArgs
execute = analyze_media
