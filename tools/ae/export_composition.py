from model.composition import AeExportCompositionArgs
from service.ae.composition import ae_export_composition

NAME = "ae_export_composition"
DESCRIPTION = "用 AE 原生渲染队列导出指定合成的 H.264 MP4 视频。可指定 render_template、output_template，以及 AE 支持的 render_settings 和 output_settings；H.264 码率、编码模式等通过已保存的 H.264 输出模块模板设置。省略输出模板时优先使用 15 Mbps。省略 comp_id 使用活动合成。目标输出文件必须尚不存在。"
INPUT_MODEL = AeExportCompositionArgs
execute = ae_export_composition
