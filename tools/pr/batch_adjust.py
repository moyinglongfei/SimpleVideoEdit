from model.tool import BatchToolArgs

from ..runtime.batch import batch_adjust

NAME = "batch_adjust"
DESCRIPTION = ("按顺序执行同一宿主的多个工具，每项提供 name 和 arguments，可用 $ref 引用前面步骤的结果。"
               "AE 支持同一工程的合成创建和图层、效果、关键帧等编辑，整批完成后统一保存和回读。"
               "AE 每步返回操作结果及 ID，详细工程状态在批量结束后同步。PR 和 AE 请分别提交批量任务。"
               "失败时保留已执行步骤并停止。")
INPUT_MODEL = BatchToolArgs
execute = batch_adjust
