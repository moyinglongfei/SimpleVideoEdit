from time import monotonic

from core.observer import HostObserver

from ..adapters.index import backend_scope
from ..adapters.pymiere.process import premiere_pid
from .crud import refresh_project, watch_state


def _observe(pid: int, previous: tuple | None, scanned: float) -> tuple[tuple | None, float, float | None]:
    if premiere_pid() != pid:
        return None, scanned, None
    target = watch_state()
    if target is None:
        return None, scanned, 4
    version = tuple(int(part) for part in target["version"].split(".")[:2] if part.isdigit())
    signal = (target["project_id"], target["project_path"], target["counter"])
    if version and version < (25, 6) and (signal != previous or monotonic() - scanned >= 3):
        with backend_scope(selected="pymiere"):
            refresh_project(target)
        return signal, monotonic(), 0.8
    return previous, scanned, 0.8


observer = HostObserver("observe_premiere_project", "premiere", _observe)
