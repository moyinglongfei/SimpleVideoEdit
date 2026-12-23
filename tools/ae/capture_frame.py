from model.composition import AeCaptureFrameArgs
from service.ae.composition import ae_capture_frame

NAME = "ae_capture_frame"
DESCRIPTION = "渲染指定或活动 AE 合成的预览帧（默认 half，可选 quarter/full；支持多时间点拼图，按原合成尺寸换算坐标）。"
INPUT_MODEL = AeCaptureFrameArgs
execute = ae_capture_frame
