from model.pr_project import PrReadProjectArgs
from service.pr.project import pr_read_project

NAME = "pr_read_project"
DESCRIPTION = "读取当前 PR 工程时间轴、脚本及素材 ID；传 full_context 获取完整上下文。"
INPUT_MODEL = PrReadProjectArgs
execute = pr_read_project
