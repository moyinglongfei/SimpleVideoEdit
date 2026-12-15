from model.sequence import PrCaptureFrameArgs
from service.pr.sequence import pr_capture_frame

NAME = "pr_capture_frame"
DESCRIPTION = "抓取活动序列的画面。可传单个 time_seconds 或数组 times_seconds，省略时抓播放头。多个时间点按给定顺序拼成一张带时间标签的 PNG。"
INPUT_MODEL = PrCaptureFrameArgs
execute = pr_capture_frame
