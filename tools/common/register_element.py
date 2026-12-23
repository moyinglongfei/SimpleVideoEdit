from model.pr_element import RegisterElementArgs
from service.element import register_element

NAME = "register_element"
DESCRIPTION = "登记或更新当前工作间素材目录（按本地路径新增/复用，或按 element_id 更新），必须填写来源 source 与自然语言分析 analyze。"
INPUT_MODEL = RegisterElementArgs
execute = register_element
