from model.pr_project import PrReadProjectArgs
from service.pr.project import pr_read_project

NAME = "pr_read_project"
DESCRIPTION = "读取当前 Premiere Pro 工程的时间轴、当前脚本及可引用的素材 ID。MCP 可用 full_context 获取完整工程上下文。"
INPUT_MODEL = PrReadProjectArgs
execute = pr_read_project
