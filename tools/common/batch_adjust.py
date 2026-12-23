from model.tool import BatchToolArgs

from ..runtime.batch import batch_adjust

NAME = "batch_adjust"
DESCRIPTION = "按顺序执行同一宿主的多个工具，支持 $ref 引用前序结果；PR 与 AE 分开提交，AE 整批完成后统一保存回读，失败时保留已执行步骤并停止。"
INPUT_MODEL = BatchToolArgs
execute = batch_adjust
