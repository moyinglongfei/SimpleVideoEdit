from time import monotonic
from os.path import normcase
from pathlib import Path

from core.observer import HostObserver
from database.repositories import ae_projects, workspaces
from exceptions import AfterEffectsError
from model.ae_project import AeReadProjectArgs
from model.workspace import HostTimeline

from ..adapters.jsxAep.process import after_effects_pid
from .crud import _call, ae_read_project
from .output.template import OUTPUT_TEMPLATES_AEP


_IGNORED_AEP_KEY = normcase(str(OUTPUT_TEMPLATES_AEP.resolve()))


def _observe(pid: int, previous: tuple | None, scanned: float) -> tuple[tuple | None, float, float | None]:
    if after_effects_pid() != pid:
        return None, scanned, None
    try:
        state = _call("watch_state", {}, timeout=2)
    except AfterEffectsError as error:
        if error.code == "ae_bridge_busy":
            return previous, scanned, 4
        if error.code in {"ae_bridge_unavailable", "ae_bridge_timeout", "ae_bridge_rejected"}:
            observer.report_state(pid, None, bridge_ready=False)
            return None, scanned, 4
        raise
    path = state.get("project_path")
    if path and normcase(str(Path(path).resolve())) == _IGNORED_AEP_KEY:
        return previous, scanned, 1.5
    comp_id = state.get("active_comp_id")
    observer.report_state(pid, HostTimeline(comp_id, state.get("active_comp_name") or "", path)
                          if comp_id is not None else None, bridge_ready=True)
    if not path:
        return None, scanned, 4
    workspace = workspaces.get_active_workspace()
    workspace_path = ae_projects.get_project_path(workspace.ae_project_id) if workspace and workspace.ae_project_id else None
    workspace_active = bool(workspace_path and normcase(str(Path(path).resolve())) == normcase(str(Path(workspace_path).resolve())))
    detail_id = comp_id if workspace_active else None
    signal = (path, detail_id, state.get("revision"))
    if signal != previous or (detail_id is not None and state.get("revision") is None and monotonic() - scanned >= 3):
        if workspace_active and type(state.get("revision")) is int:
            cached = ae_projects.get_revision_snapshot(workspace.ae_project_id, state["revision"], comp_id, None)
            if cached is not None:
                return signal, monotonic(), 0.8
        snapshot = ae_read_project(AeReadProjectArgs(project_path=path), comp_ids=[detail_id] if detail_id is not None else [])
        return (path, detail_id, snapshot.get("revision")), monotonic(), 0.8
    return previous, scanned, 0.8


observer = HostObserver("observe_ae_project", "after_effects", _observe, after_effects_pid)
