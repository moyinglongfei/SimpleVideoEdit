import logging
from collections.abc import Callable
from threading import Lock
from typing import Any
from uuid import UUID

from fastapi import HTTPException


_logger = logging.getLogger(__name__)
_lock = Lock()
_tasks: dict[UUID, dict[str, Any]] = {}
_HISTORY_LIMIT = 32


def create_batch_task(task_id: UUID, total: int, queue_order: int) -> dict[str, Any]:
    with _lock:
        task = {"task_id": str(task_id), "status": "queued", "total_steps": total,
                "processed_steps": 0, "current_tool": None, "queue_order": str(queue_order)}
        _tasks[task_id] = task
        return task.copy()


def get_batch_task(task_id: UUID) -> dict[str, Any]:
    with _lock:
        task = _tasks.get(task_id)
        if task is None:
            raise HTTPException(404, {"code": "batch_task_not_found", "message": "找不到该批量任务。"})
        return task.copy()


def run_batch_task(task_id: UUID, execute: Callable[[Callable[[int, str | None], None]], dict]) -> None:
    def report(processed: int, current_tool: str | None) -> None:
        with _lock:
            _tasks[task_id].update(processed_steps=processed, current_tool=current_tool)

    with _lock:
        _tasks[task_id]["status"] = "running"
    try:
        result = execute(report)
        final = {"status": "completed" if result["completed"] else "failed", "result": result}
    except HTTPException as error:
        final = {"status": "failed", "error": {"http_status": error.status_code, "detail": error.detail}}
    except Exception:
        _logger.exception("批量任务执行失败（%s）", task_id)
        final = {"status": "failed", "error": {"http_status": 500, "detail": {
            "code": "internal_error", "message": "批量任务执行失败。",
        }}}
    with _lock:
        _tasks[task_id].update(final, current_tool=None)
        finished = [key for key, task in _tasks.items() if task["status"] in {"completed", "failed"}]
        for key in finished[:-_HISTORY_LIMIT]:
            del _tasks[key]
