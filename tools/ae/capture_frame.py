from model.ae_composition import CaptureFrameArgs
from service.ae.composition import capture_frame

NAME = "ae_capture_frame"
DESCRIPTION = "在 After Effects 渲染当前合成的指定帧供查看。可传多个时间点，返回一张带标签的 PNG。"
INPUT_MODEL = CaptureFrameArgs
execute = capture_frame
