import logging
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from database.connection import DatabaseError
from exceptions import PremiereError
from model.pr_project import ProjectEditArgs
from tools.runtime.operation_log import record_project_path

from ..adapters.index import backend_scope
from ..adapters.pymiere.connection import BatchEditSession, batch_edit_scope
from .crud import autosave_project, read_snapshot, refresh_project
from .repository import changes_since, sync_project

_logger = logging.getLogger(__name__)


class BatchEditRun:
    """共享同一工程中的前置检查、保存和版本落库。"""

    def __init__(self, target: dict[str, str], current: dict, execute: Callable[[str, BaseModel], dict],
                 version_conflict: Callable[[str, int], PremiereError]) -> None:
        self.target = target
        self.version = current["edit_version"]
        self.session = BatchEditSession(target, current["fingerprint"], current["active_sequence_id"],
                                        current.get("clip_sources", {}))
        self._execute = execute
        self._version_conflict = version_conflict
        self.changed = False
        self.unconfirmed = False
        self.element_metadata: list[dict] = []

    def invoke(self, name: str, inputs: BaseModel) -> dict:
        attempts = self.session.attempts
        with backend_scope(selected="pymiere"), batch_edit_scope(self.session):
            try:
                result = self._execute(name, inputs)
            except PremiereError as error:
                if error.code == "project_changed":
                    refresh_project(self.target)
                    raise self._version_conflict(self.target["project_id"], self.version) from error
                self.unconfirmed = error.code == "rollback_failed" or error.status >= 500 and self.session.attempts > attempts
                raise
            except Exception:
                self.unconfirmed = self.session.attempts > attempts
                raise

        result.pop("_element", None)
        result.pop("_revision_snapshot", None)
        metadata = result.pop("_element_metadata", None)
        if metadata is not None:
            self.element_metadata.append(metadata)
        if result.get("mutation_error"):
            self.unconfirmed = True
        elif isinstance(inputs, ProjectEditArgs) and not result.get("unchanged"):
            self.changed = True
        if name == "create_sequence" and result.get("sequence_id"):
            self.session.sequence_id = result["sequence_id"]
            self.session.clip_sources.clear()
        return result

    def finish(self, action: str, *, include_changes: bool) -> dict:
        with backend_scope(selected="pymiere"):
            project_id = self.target["project_id"]
            result = {"project_id": project_id, "edit_version": self.version}
            if not (self.changed or self.session.attempts or self.session.save_requested):
                return {}
            record_project_path(Path(self.target["project_path"]))
            if self.unconfirmed and self.session.save_requested:
                result.update(saved=False, save_error={"code": "batch_save_deferred",
                              "message": "部分改动未能确认，已同步实际状态，暂未保存工程。"})
            elif self.session.save_requested:
                result.update(autosave_project(self.target, {}))
            try:
                snapshot = read_snapshot(self.target)["snapshot"]
                result["edit_version"] = sync_project(
                    snapshot, action=action, saved=result.get("saved") is True, record_unchanged=self.changed,
                    **({"element_metadata": self.element_metadata} if self.element_metadata else {}),
                )
                if include_changes:
                    revisions = changes_since(project_id, self.version)
                    if revisions is not None:
                        result["project_changes"] = revisions["changes"]
            except (PremiereError, OSError, DatabaseError):
                _logger.exception("批量改动无法同步到工程目录")
                result.pop("edit_version", None)
                result["catalog_error"] = "project_catalog_write_failed"
            return result
