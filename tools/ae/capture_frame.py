from model.composition import AeCaptureFrameArgs
from service.ae.composition import ae_capture_frame

NAME = "ae_capture_frame"
DESCRIPTION = "在 After Effects 渲染当前合成的指定帧供查看。可传多个时间点，返回一张带标签的 PNG。"
INPUT_MODEL = AeCaptureFrameArgs
execute = ae_capture_frame
