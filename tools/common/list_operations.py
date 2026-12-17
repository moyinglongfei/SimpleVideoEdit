from database.repositories.operation_log import recent_operations
from model.tool import ListOperationsArgs

NAME = "list_operations"
DESCRIPTION = "按时间倒序读取 SimpleVideoEdit 的操作记录。传入 before_id 可继续读取更早的记录。"
INPUT_MODEL = ListOperationsArgs


def execute(args: ListOperationsArgs) -> dict:
    return {"operations": recent_operations(args.limit, args.before_id)}
