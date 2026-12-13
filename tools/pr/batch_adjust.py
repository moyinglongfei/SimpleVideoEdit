from model.tool import BatchToolArgs

from ..runtime.batch import batch_adjust

NAME = "premiere_batch_adjust"
DESCRIPTION = "按顺序执行多个已注册工具。每项提供 name 和 arguments，可用 $ref 引用前面步骤的结果。失败时保留已执行步骤并停止。"
INPUT_MODEL = BatchToolArgs
execute = batch_adjust
