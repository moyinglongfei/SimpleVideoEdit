import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from core.workspace import get_current_workspace, require_workspace_project_id
from database.connection import DatabaseError
from exceptions import PremiereError, WorkspaceProjectNotFound
from model.element import NativePlacementArgs
from model.pr_project import ProjectArgs, ProjectEditArgs
from model.tool import BatchToolArgs
from service.pr.adapters.index import backend_scope
from service.pr.adapters.pymiere.connection import BatchEditSession, batch_edit_scope
from service.pr.project import autosave_project, changes_since, read_snapshot, refresh_project, sync_project

from .operation_log import log_batch_steps, log_tool_arguments, log_tool_result, record_operation, record_project_path

_logger = logging.getLogger(__name__)
_REFERENCE = re.compile(r"(0|[1-9][0-9]*)\.([^.]+(?:\.[^.]+)*)")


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
        if name == "premiere_create_sequence" and result.get("sequence_id"):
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


def _selects_project(name: str, arguments: dict) -> bool:
    return name in {"premiere_switch_project", "premiere_open_project"} or (
        name == "premiere_create_project" and arguments.get("switch_workspace") is True
    )


def needs_initial_version(calls: Any, models: dict[str, type[BaseModel]]) -> bool:
    """判断是否会先修改当前工作间的工程。切换目标后由前序结果提供版本。"""
    if not isinstance(calls, list):
        return False
    for call in calls:
        if not isinstance(call, dict) or not isinstance(call.get("name"), str):
            continue
        name = call["name"]
        arguments = call.get("arguments", {})
        if isinstance(arguments, dict) and _selects_project(name, arguments):
            return False
        model = models.get(name)
        if model is not None and issubclass(model, ProjectEditArgs):
            return True
    return False


def _resolve(value: Any, index: int, previous: list[dict] | None) -> Any:
    """预先校验引用方向，执行时只从已经完成的结果里取值。"""
    if isinstance(value, list):
        return [_resolve(item, index, previous) for item in value]
    if not isinstance(value, dict):
        return value
    if "$ref" not in value:
        return {key: _resolve(item, index, previous) for key, item in value.items()}
    reference = value["$ref"]
    match = _REFERENCE.fullmatch(reference) if len(value) == 1 and isinstance(reference, str) else None
    if match is None or len(match[1]) > len(str(index)) or int(match[1]) >= index:
        raise PremiereError("batch_invalid_reference", 422, "请用类似 0.clip_id 的引用指向前序步骤。")
    if previous is None:
        return value
    resolved: Any = previous[int(match[1])]["result"]
    try:
        for part in match[2].split("."):
            resolved = resolved[int(part)] if isinstance(resolved, list) and part.isascii() and part.isdigit() else resolved[part]
    except (KeyError, ValueError, IndexError, TypeError) as error:
        raise PremiereError("batch_reference_not_found", 422, "前序工具结果中找不到引用的字段。",
                            details={"reference": reference}) from error
    return resolved


def _validation_error(error: ValidationError) -> PremiereError:
    return PremiereError("validation_error", 422, "工具参数不符合要求。", details={
        "validation": error.errors(include_context=False, include_input=False, include_url=False),
    })


def _validate_calls(args: BatchToolArgs, models: dict[str, type[BaseModel]], batch_name: str) -> None:
    for index, call in enumerate(args.calls):
        try:
            if call.name not in models or call.name == batch_name:
                raise PremiereError("batch_invalid_tool", 422, "该工具无法作为批量步骤调用。")
            _resolve(call.arguments, index, None)
            # 无引用的参数直接用原模型校验，避免无效请求执行到中途。
            if not _has_references(call.arguments):
                models[call.name].model_validate(call.arguments)
        except (PremiereError, ValidationError) as cause:
            error = _validation_error(cause) if isinstance(cause, ValidationError) else cause
            raise PremiereError(error.code, error.status, str(error), details={
                **error.details, "failed_index": index, "name": call.name,
            }) from cause


def _has_references(value: Any) -> bool:
    if isinstance(value, dict):
        return "$ref" in value or any(_has_references(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_references(item) for item in value)
    return False


def batch_adjust(
    args: BatchToolArgs, *, expected_version: int | None = None, include_changes: bool = False,
    progress: Callable[[int, str | None], None] | None = None,
) -> dict:
    """在同一个队列任务中执行批量步骤。"""
    from .dispatch import PR_TOOLS, dispatch_step, start_batch_edit

    return _execute_batch(
        args, models={name: tool.INPUT_MODEL for name, tool in PR_TOOLS.items()}, batch_name="premiere_batch_adjust",
        invoke=dispatch_step, start_edit=start_batch_edit,
        expected_version=expected_version, include_changes=include_changes, progress=progress,
    )


def _execute_batch(
    args: BatchToolArgs, *, models: dict[str, type[BaseModel]], batch_name: str,
    invoke: Callable[..., dict], start_edit: Callable[[str, int], BatchEditRun],
    expected_version: int | None, include_changes: bool,
    progress: Callable[[int, str | None], None] | None = None,
) -> dict:
    """顺序执行批量步骤，并统一保存和同步同一组编辑。"""
    _validate_calls(args, models, batch_name)
    needs_version = needs_initial_version([call.model_dump() for call in args.calls], models)
    workspace = get_current_workspace()
    project_id = workspace.pr_project_id if workspace is not None else None
    if args.project_id is not None or needs_version:
        project_id = require_workspace_project_id(args.project_id)
    if needs_version and expected_version is None:
        raise PremiereError("project_version_required", 422, "请在批量请求外层提供计划所依据的工程版本。")

    results: list[dict] = []
    changes: dict[str, list] = {}
    version = expected_version
    sequence_id = args.sequence_id
    workspace_switched = False
    editor: BatchEditRun | None = None
    finalization: dict = {}

    def finish_edits() -> bool:
        nonlocal editor, version
        if editor is None:
            return True
        result = editor.finish(batch_name, include_changes=include_changes)
        editor = None
        revisions = result.get("project_changes")
        if revisions is not None:
            changes.setdefault(result["project_id"], []).extend(revisions)
        if "edit_version" in result:
            version = result["edit_version"]
        finalization.update({key: result[key] for key in ("saved", "save_error", "catalog_error") if key in result})
        return result.get("saved") is not False and not result.get("catalog_error")

    for index, call in enumerate(args.calls):
        model = models[call.name]
        edit = issubclass(model, ProjectEditArgs)
        grouped = (edit and not issubclass(model, NativePlacementArgs)) or (
            editor is not None and call.name in {"premiere_read_effect_parameters", "premiere_read_clip"}
        )
        if not grouped and not finish_edits():
            break
        if progress is not None:
            progress(index, call.name)
        step: dict[str, Any] = {"index": index, "name": call.name}
        with record_operation(call.name, persist=False) as operation:
            try:
                arguments = _resolve(call.arguments, index, results)
                if issubclass(model, ProjectArgs) and project_id is not None:
                    if arguments.get("project_id") is None:
                        arguments["project_id"] = project_id
                    sequence = model.model_fields.get("sequence_id")
                    if sequence_id and sequence and not sequence.is_required() and arguments.get("sequence_id") is None:
                        arguments["sequence_id"] = sequence_id
                inputs = model.model_validate(arguments)
                log_tool_arguments(operation, inputs, version if edit else None)
                if grouped:
                    if project_id is None or version is None:
                        raise PremiereError("project_version_required", 422, "批量编辑需要已确认的工程版本。")
                    if isinstance(inputs, ProjectArgs) and inputs.project_id != project_id:
                        require_workspace_project_id(inputs.project_id)
                    if editor is None:
                        editor = start_edit(project_id, version)
                    result = editor.invoke(call.name, inputs)
                else:
                    result = invoke(call.name, inputs, expected_version=version if edit else None, include_changes=include_changes)
            except (PremiereError, ValidationError, WorkspaceProjectNotFound, DatabaseError) as cause:
                if isinstance(cause, PremiereError):
                    error = cause
                elif isinstance(cause, ValidationError):
                    error = _validation_error(cause)
                elif isinstance(cause, WorkspaceProjectNotFound):
                    error = PremiereError("workspace_not_found", 404, str(cause))
                else:
                    error = PremiereError("project_catalog_unavailable", 503, "暂时无法读取工程版本。")
                operation.error_code = error.code
                if error.code == "version_conflict" and project_id is not None:
                    if not results:
                        log_batch_steps([{"name": call.name, "status": "failed", "error": {"code": error.code}}],
                                        len(args.calls) - 1)
                        raise error from None
                    version = error.details.get("current_version", version)
                    if include_changes:
                        changes.setdefault(project_id, []).extend(error.details.get("changes", []))
                step.update(status="failed", error={"code": error.code, "message": str(error),
                                                    "http_status": error.status, **error.details})
            except Exception:
                _logger.exception("批量工具步骤执行失败（%s）", call.name)
                step.update(status="failed", error={"code": "internal_error", "message": "工具执行失败。", "http_status": 500})
            else:
                log_tool_result(operation, result)
                step.update(status=operation.status, result=result)
                if operation.error_code:
                    step["error"] = {"code": operation.error_code}
                if call.name in {"premiere_switch_project", "premiere_open_project"} or result.get("workspace_switched"):
                    project_id = result["project_id"]
                    version = result.get("edit_version")
                    sequence_id = result.get("active_sequence_id")
                    workspace_switched = True
                elif call.name == "premiere_switch_sequence":
                    sequence_id = result["active_sequence_id"]
                elif call.name in {"premiere_quit_app", "premiere_restart_app"}:
                    sequence_id = None
                elif edit and result.get("project_id") == project_id:
                    if isinstance(result.get("edit_version"), int):
                        version = result["edit_version"]
                    if call.name == "premiere_create_sequence" and result.get("sequence_id"):
                        sequence_id = result["sequence_id"]
                if sequence_id is None and result.get("project_id") == project_id:
                    sequence_id = result.get("active_sequence_id") or result.get("sequence_id")
                revisions = result.pop("project_changes", None)
                if revisions is not None and result.get("project_id"):
                    changes.setdefault(result["project_id"], []).extend(revisions)
        results.append(step)
        if progress is not None:
            progress(len(results), None)
        if step["status"] != "succeeded":
            break

    finalized = finish_edits() and finalization.get("saved") is not False and not finalization.get("catalog_error")
    skipped = len(args.calls) - len(results)
    failed_step = bool(results and results[-1]["status"] != "succeeded")
    payload: dict[str, Any] = {**finalization, "results": results, "skipped_count": skipped,
                               "completed": finalized and not failed_step and skipped == 0}
    if failed_step:
        payload.update(failed_index=results[-1]["index"], mutation_error="batch_step_failed")
    if project_id is not None:
        payload["project_id"] = project_id
        if isinstance(version, int) and not payload.get("catalog_error"):
            payload["edit_version"] = version
        if include_changes and project_id in changes:
            payload["project_changes"] = changes[project_id]
    if sequence_id is not None:
        payload["active_sequence_id"] = sequence_id
    if workspace_switched:
        payload["workspace_switched"] = True
    log_batch_steps(results, skipped)
    return payload
