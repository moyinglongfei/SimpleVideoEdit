from time import monotonic

from core.observer import HostObserver
from exceptions import AfterEffectsError
from model.ae_project import AeReadProjectArgs

from ..adapters.jsxAep.process import after_effects_pid
from .crud import _call, ae_read_project


def _observe(pid: int, previous: tuple | None, scanned: float) -> tuple[tuple | None, float, float | None]:
    if after_effects_pid() != pid:
        return None, scanned, None
    try:
        state = _call("watch_state", {}, timeout=2)
    except AfterEffectsError as error:
        if error.code in {"ae_bridge_unavailable", "ae_bridge_timeout"}:
            return None, scanned, 4
        raise
    path = state.get("project_path")
    if not path:
        return None, scanned, 4
    signal = (path, state.get("revision"))
    if signal != previous or monotonic() - scanned >= 3:
        snapshot = ae_read_project(AeReadProjectArgs(project_path=path))
        return (path, snapshot.get("revision")), monotonic(), 0.8
    return previous, scanned, 0.8


observer = HostObserver("observe_ae_project", "after_effects", _observe)
