import json
from pathlib import Path
from time import monotonic, sleep
from typing import Any
from urllib.parse import unquote

import httpx

from exceptions import AfterEffectsError

PANEL_URL = "http://127.0.0.1:2000/"
_PANEL_PING = "AfterEffects is alive"
_SCRIPT_ERROR = "__SVE_AE_SCRIPT_ERROR__"
_JSX_DIR = Path(__file__).with_name("jsx")


def read_script(name: str) -> str:
    return (_JSX_DIR / name).read_text(encoding="utf-8")


_EVALUATE = read_script("evaluate.jsx")


def _request(method: str, timeout: float, *, payload: dict | None = None) -> str:
    try:
        with httpx.Client(trust_env=False, timeout=httpx.Timeout(timeout, connect=1)) as client:
            response = client.request(method, PANEL_URL, json=payload)
            response.raise_for_status()
            return response.content.decode("utf-8")
    except (httpx.ReadTimeout, httpx.WriteTimeout) as error:
        raise AfterEffectsError("ae_bridge_timeout", 504, "等待 After Effects 桥接响应超时。") from error
    except httpx.RequestError as error:
        raise AfterEffectsError("ae_bridge_unavailable", 503, "无法连接 After Effects 桥接。请确认已安装 AE Link，并在安装后重启 AE。") from error
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 409 and error.response.text.strip() == "AfterEffects is busy":
            raise AfterEffectsError("ae_bridge_busy", 409, "AE 仍在处理上一条 JSX，请等它完成后再操作。") from error
        raise AfterEffectsError("ae_bridge_rejected", 502, "After Effects 桥接拒绝了请求。",
                                details={"bridge_status": error.response.status_code}) from error
    except UnicodeDecodeError as error:
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 桥接返回了无效的 UTF-8。") from error


def ping(*, timeout: float = 2) -> bool:
    """检查本机面板是否提供兼容的 HTTP 接口。"""
    try:
        return _request("GET", timeout).strip() == _PANEL_PING
    except AfterEffectsError:
        return False


def _send_script(script: str, timeout: float) -> str:
    if not script.strip():
        raise ValueError("JSX 脚本不能为空。")
    wrapped = (
        "try {\n" + script + "\n} catch (aeBridgeError) {\n"
        f'    "{_SCRIPT_ERROR}" + encodeURIComponent(String(aeBridgeError.message || aeBridgeError))\n'
        "        + '|' + String(aeBridgeError.line || 0);\n"
        "}"
    )
    deadline = monotonic() + 120
    while True:
        try:
            response = _request("POST", timeout, payload={"to_eval": wrapped})
            break
        except AfterEffectsError as error:
            if error.code != "ae_bridge_busy" or monotonic() >= deadline:
                raise
            sleep(0.5)
    if response.strip() == "EvalScript error.":
        raise AfterEffectsError("ae_script_failed", 502, "After Effects 无法执行 JSX。")
    if response.startswith(_SCRIPT_ERROR):
        message, _, line = response[len(_SCRIPT_ERROR):].rpartition("|")
        line_number = int(line) if line.isascii() and line.isdecimal() else 0
        details = {"jsx_line": line_number} if line_number > 0 else None
        raise AfterEffectsError("ae_script_failed", 502, unquote(message) or "After Effects 执行 JSX 失败。", details=details)
    return response


def run_script(script: str, *, timeout: float = 10) -> Any:
    """发送原始 JSX，兼容桥接返回的 JSON 和文本。"""
    response = _send_script(script, timeout)
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        return response


def evaluate(script: str, arguments: dict[str, Any], *, timeout: float = 10) -> Any:
    """以 args 传入 JSON 参数，执行 JSX 函数体并读取其返回值。"""
    if not script.strip():
        raise ValueError("JSX 脚本不能为空。")
    payload = json.dumps(arguments, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    executable = _EVALUATE.replace("// __JSX_BODY__", script, 1).replace("__ARGUMENTS__", payload, 1)
    response = _send_script(executable, timeout)
    try:
        return json.loads(response)
    except json.JSONDecodeError as error:
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 没有返回有效的 JSON。") from error
