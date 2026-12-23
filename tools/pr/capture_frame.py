from model.sequence import PrCaptureFrameArgs
from service.pr.sequence import pr_capture_frame

NAME = "pr_capture_frame"
DESCRIPTION = "抓取活动序列预览帧（传 time_seconds / times_seconds，省略抓播放头；多时间点拼成带标签 PNG）。"
INPUT_MODEL = PrCaptureFrameArgs
execute = pr_capture_frame
