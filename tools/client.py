from typing import Any
from urllib.parse import quote

import requests

from tools.runtime.dispatch import AE_TOOLS

_MEDIA_TOOLS = {"analyze_media", "download_media"}
_TOOLS_WITHOUT_VERSION_UPDATE = {
    "analyze_audio", "switch_sequence", "pr_create_script", "pr_edit_script_item",
    "register_element",
    "get_queue_status", "export_sequence",
} | _MEDIA_TOOLS
_PREMIERE_LIFECYCLE_TOOLS = {
    "pr_open_project", "pr_close_project", "pr_start_app", "pr_quit_app", "restart_app",
}


class ProjectToolSession:
    def __init__(self, base_url: str = "http://127.0.0.1:8000") -> None:
        """初始化客户端的后端地址和本地项目版本。"""
        self.base_url = base_url.rstrip("/")
        self.project_id: str | None = None
        self.edit_version: int | None = None

    def read(self, project_id: str | None = None) -> dict[str, Any]:
        """默认读取当前工作间的项目详情，并记住它的编辑版本。"""
        path = "/api/project" if project_id is None else f"/api/projects/{quote(project_id, safe='')}"
        response = requests.get(f"{self.base_url}{path}", timeout=10)
        response.raise_for_status()
        context = response.json()
        self.project_id = context["project"]["project_id"]
        self.edit_version = context["project"]["edit_version"]
        return context

    def invoke(self, tool: str, **arguments: Any) -> dict[str, Any]:
        """调用工具，并根据执行结果或冲突响应更新本地版本。"""
        is_ae = tool in AE_TOOLS
        if tool == "batch_adjust":
            if self.project_id is not None and self.edit_version is not None:
                arguments.setdefault("project_id", self.project_id)
                if arguments["project_id"] == self.project_id:
                    arguments.setdefault("expected_version", self.edit_version)
        elif not is_ae and tool not in _TOOLS_WITHOUT_VERSION_UPDATE | _PREMIERE_LIFECYCLE_TOOLS and tool not in {
            "pr_read_project", "pr_create_project", "switch_project", "pr_read_effects",
            "pr_read_effect_parameters", "read_clip",
        }:
            if self.project_id is None or self.edit_version is None:
                raise ValueError("请先读取当前工作间的工程上下文。")
            arguments.setdefault("project_id", self.project_id)
            if arguments["project_id"] != self.project_id and "expected_version" not in arguments:
                raise ValueError("请先读取指定工程的版本。")
            arguments.setdefault("expected_version", self.edit_version)
        response = requests.post(f"{self.base_url}/api/tools/{tool}/invoke", json=arguments,
                                 timeout=(3, 10) if tool == "get_queue_status" else (3, None))
        if not is_ae and response.status_code == 409:
            detail = response.json().get("detail")
            if isinstance(detail, dict) and detail.get("code") == "version_conflict":
                self.edit_version = detail["current_version"]
                return {"conflict": detail}
        response.raise_for_status()
        result = response.json()
        if tool in {"pr_quit_app", "restart_app"}:
            self.project_id = self.edit_version = None
        if (not is_ae and "project_id" in result and tool not in _TOOLS_WITHOUT_VERSION_UPDATE
                and (tool != "pr_create_project" or result.get("workspace_switched"))):
            self.project_id = result["project_id"]
            if tool != "batch_adjust" or "edit_version" in result:
                self.edit_version = result.get("edit_version")
        return result
