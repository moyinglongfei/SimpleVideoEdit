from time import monotonic

from core.observer import HostObserver
from model.workspace import HostTimeline

from ..adapters.index import backend_scope
from ..adapters.pymiere.process import premiere_pid
from .crud import refresh_project, watch_state


def _observe(pid: int, previous: tuple | None, scanned: float) -> tuple[tuple | None, float, float | None]:
    if premiere_pid() != pid:
        return None, scanned, None
    target = watch_state()
    sequence_id = target.get("active_sequence_id") if target else None
    observer.report_state(pid, HostTimeline(
        sequence_id, target.get("active_sequence_name") or "", target.get("project_path"),
    ) if target and sequence_id is not None else None, bridge_ready=target is not None)
    if not target or not target.get("project_path"):
        return None, scanned, 4
    version = tuple(int(part) for part in target["version"].split(".")[:2] if part.isdigit())
    signal = (target["project_id"], target["project_path"], target["counter"])
    if version and version < (25, 6) and (signal != previous or monotonic() - scanned >= 3):
        with backend_scope(selected="pymiere"):
            refresh_project(target)
        return signal, monotonic(), 0.8
    return previous, scanned, 0.8


observer = HostObserver("observe_pr_project", "premiere", _observe, premiere_pid)
