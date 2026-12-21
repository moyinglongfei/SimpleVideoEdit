from model.composition import AeCaptureFrameArgs
from service.ae.composition import ae_capture_frame

NAME = "ae_capture_frame"
DESCRIPTION = "在 After Effects 渲染指定 comp_id 的合成帧供查看，省略 comp_id 时使用活动合成。默认半分辨率，resolution 可选 quarter 或 full。原生分辨率设置不可用时自动缩小导出的预览。可传多个时间点，返回带标签的 PNG；根据 composition_width 和 composition_height 换算到原合成的坐标。"
INPUT_MODEL = AeCaptureFrameArgs
execute = ae_capture_frame
