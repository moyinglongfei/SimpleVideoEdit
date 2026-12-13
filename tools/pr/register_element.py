from model.element import RegisterElementArgs
from service.element import register_element

NAME = "premiere_register_element"
DESCRIPTION = (
    "找到素材后主动登记到当前工作间工程的素材目录，再用返回的 element_id 在脚本中引用。"
    "用本地文件绝对路径新增或复用记录，也可用已有 element_id 更新。"
    "必须写素材的实际发现来源 source 和自然语言分析 analyze，可补充类型、大小、原始宽高和结构化分析。"
)
INPUT_MODEL = RegisterElementArgs
execute = register_element
