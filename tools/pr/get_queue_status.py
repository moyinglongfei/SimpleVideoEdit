from core.operations import operation_queue
from model.tool import QueueStatusArgs

NAME = "premiere_get_queue_status"
DESCRIPTION = "立即查询 Premiere、After Effects 和本地任务队列，返回所有待办的位置和正在执行的任务。"
INPUT_MODEL = QueueStatusArgs


def execute(_: QueueStatusArgs) -> dict:
    return operation_queue.status()
