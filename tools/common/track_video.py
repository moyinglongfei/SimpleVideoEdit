from model.pr_element import TrackVideoArgs
from service.element.ana import track_video

NAME = "track_video"
DESCRIPTION = (
    "用 OpenCV 双向追踪参考视频平面元素（复现参考动效前请先调 read_prompt(prompt_id=\"reference-motion\")）。"
    "传原视频 media_path、锚点帧与 region；彩色棋盘格用 tracking_method=checker_grid；"
    "生长/擦除/遮罩揭示传 analyze_visibility=true；仅难判缓动时传 fit_curves=true 作参考，禁止逐帧照搬。"
)
INPUT_MODEL = TrackVideoArgs
execute = track_video
