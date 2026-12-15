"""序列操作的公开入口。支持创建、切换和抓取预览帧。"""

from .crud import pr_capture_frame, create_sequence, switch_sequence

__all__ = ["pr_capture_frame", "create_sequence", "switch_sequence"]
