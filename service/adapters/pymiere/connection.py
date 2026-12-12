import json
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from subprocess import SubprocessError
from typing import Any
from urllib.parse import quote

from exceptions import PremiereError
from tools.runtime.operation_log import record_project_path

from .premiere import ACTIVE_PROJECT_SCRIPT, BATCH_GUARD_SCRIPT, REVISION_GUARD_SCRIPT

_expected_fingerprint: ContextVar[str | None] = ContextVar("project_fingerprint", default=None)


@dataclass
class BatchEditSession:
    target: dict[str, str]
    fingerprint: str | None
    sequence_id: str | None
    clip_sources: dict[str, dict] = field(default_factory=dict)
    attempts: int = 0
    save_requested: bool = False


_batch_edit: ContextVar[BatchEditSession | None] = ContextVar("premiere_batch_edit", default=None)


def current_batch_edit() -> BatchEditSession | None:
    return _batch_edit.get()


@contextmanager
def batch_edit_scope(session: BatchEditSession):
    token = _batch_edit.set(session)
    try:
        yield
    finally:
        _batch_edit.reset(token)


@contextmanager
def guard_project(fingerprint: str | None):
    """在当前调用范围内传递写入前要核对的工程指纹。"""
    token = _expected_fingerprint.set(fingerprint)
    try:
        yield
    finally:
        _expected_fingerprint.reset(token)


def run_script(script: str) -> Any:
    """通过 Pymiere 执行 ExtendScript 并转换桥接错误。"""
    try:
        from pymiere.core import ExtendScriptError, eval_script
    except ImportError as error:
        raise PremiereError("pymiere_unavailable", 503, "当前 Python 环境无法加载 Pymiere。") from error

    try:
        return eval_script(script)
    except (OSError, ValueError, SubprocessError, NotImplementedError) as error:
        raise PremiereError("bridge_unavailable", 503, "无法连接 Premiere Pro。请启动 Premiere Pro 并打开 Pymiere Link。") from error
    except ExtendScriptError as error:
        raise PremiereError("edit_failed", 502, "Premiere Pro 执行失败，请检查时间轴后再试。") from error


def get_active_project(
    project_id: str | None = None, *, timeout: tuple[float, float] | None = None,
) -> dict[str, str]:
    """读取当前已保存的工程，并按需核对工程 ID。"""
    project = (run_script(ACTIVE_PROJECT_SCRIPT) if timeout is None
               else run_observation(ACTIVE_PROJECT_SCRIPT, timeout))
    if project is None:
        raise PremiereError("no_project", 409, "请先在 Premiere Pro 中打开已保存的工程。")
    if not isinstance(project, dict) or not isinstance(project.get("project_id"), str):
        raise PremiereError("edit_failed", 502, "Premiere Pro 返回了无法识别的工程信息。")
    path = project.get("project_path")
    if not isinstance(path, str) or not path:
        raise PremiereError("no_project", 409, "请先在 Premiere Pro 中打开已保存的工程。")
    if project_id and project["project_id"] != project_id:
        raise PremiereError("project_mismatch", 409, "当前激活的工程与请求不一致。")
    return project


def get_workspace_project(project_id: str | None) -> dict[str, str]:
    """定位工作间的活动工程，并关联操作日志。"""
    if project_id is None:
        raise PremiereError("workspace_project_required", 409, "请先为工作间选择一个 Premiere 工程。")
    batch = current_batch_edit()
    project = batch.target if batch is not None and batch.target["project_id"] == project_id else get_active_project(project_id)
    record_project_path(Path(project["project_path"]))
    return project


def evaluate(
    script: str, arguments: dict, result_key: str, failures: dict[str, tuple[int, str]], *, revision: bool = False,
    timeout: tuple[float, float] | None = None,
) -> dict:
    """传入 JSX 参数，按需核对工程指纹，并校验返回结构。"""
    # URL 编码可避免 Pymiere 转义反斜杠时改变参数内容。
    payload = quote(json.dumps(arguments), safe="")
    script = script.replace("__TOOL_ARGUMENTS__", payload, 1)
    batch = current_batch_edit() if revision else None
    if batch is not None and batch.fingerprint is not None:
        expected = json.dumps(batch.fingerprint)
        inner = script.strip().removesuffix(";")
        script = BATCH_GUARD_SCRIPT.replace("__EXPECTED_FINGERPRINT__", expected, 1).replace("__TOOL_SCRIPT__", inner, 1)
    elif revision and batch is None:
        expected = json.dumps(_expected_fingerprint.get())
        script = REVISION_GUARD_SCRIPT.replace("__EXPECTED_FINGERPRINT__", expected, 1).replace(
            "__TOOL_SCRIPT__", script, 1,
        )
    attempts_before = batch.attempts if batch is not None else 0
    if batch is not None:
        batch.attempts += 1
    result = run_script(script) if timeout is None else run_observation(script, timeout)
    if batch is not None:
        if isinstance(result, dict) and result.get("failure") == "project_changed":
            batch.attempts = attempts_before
        else:
            batch.fingerprint = None
    if not isinstance(result, dict) or result_key not in result:
        code = result.get("failure", "edit_failed") if isinstance(result, dict) else "edit_failed"
        if code == "project_changed":
            raise PremiereError(code, 409, "Premiere 工程在写入前发生了变化。")
        status, message = failures.get(code, (502, "Premiere Pro 返回了无法识别的结果，请检查时间轴后再试。"))
        details = result.get("details") if isinstance(result, dict) else None
        raise PremiereError(code, status, message, details=details if isinstance(details, dict) else None)
    return result


def run_observation(script: str, timeout: tuple[float, float]) -> Any:
    """带连接和读取超时调用 Pymiere Link，解析 JSON 响应。"""
    import requests
    try:
        from pymiere.core import PANEL_URL
    except ImportError as error:
        raise PremiereError("pymiere_unavailable", 503, "当前 Python 环境无法加载 Pymiere。") from error

    escaped = script.replace("\\", "\\\\")
    code = "try{\n" + escaped + "\n}catch(e){e.error=true;ExtendJSON.stringify(e)}"
    try:
        response = requests.post(PANEL_URL, json={"to_eval": code}, timeout=timeout)
        response.raise_for_status()
        return json.loads(response.content)
    except (requests.RequestException, ValueError) as error:
        raise PremiereError("bridge_unavailable", 503, "无法读取 Premiere 当前状态。") from error
