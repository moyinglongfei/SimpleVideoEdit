from model.composition import AeExportCompositionArgs
from service.ae.project.output import ae_export_composition

NAME = "ae_export_composition"
DESCRIPTION = "用 AE 原生渲染队列导出指定或活动合成。支持指定 output_template 或 output_format（省略时按扩展名查偏好设置，缺模板时自动从内置种子注册本机支持的格式），支持整条合成、工作区或自定义 start_seconds/end_seconds 片段导出。目标路径必须尚不存在。"
INPUT_MODEL = AeExportCompositionArgs
execute = ae_export_composition
