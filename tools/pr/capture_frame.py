from model.sequence import CaptureFrameArgs
from service.pr.sequence import capture_frame

NAME = "premiere_capture_frame"
DESCRIPTION = "抓取活动序列的画面。可传单个 time_seconds 或数组 times_seconds，省略时抓播放头。多个时间点按给定顺序拼成一张带时间标签的 PNG。"
INPUT_MODEL = CaptureFrameArgs
execute = capture_frame
