from database.repositories.pr_project_revisions import _diff

from .tool_notifications import ToolCheck

SCRIPT_UPDATE = "script_context"


def _indexed(projects: dict) -> dict:
    def item_tree(item: dict) -> dict:
        scene = item.get("scene_layout")
        if scene is None:
            return item
        return {**item, "scene_layout": {**scene, "layouts": {str(layout["layer_order"]): layout for layout in scene["layouts"]}}}

    def script_tree(script: dict) -> dict:
        return {**script, "chapters": {
            chapter["chapter_id"]: {**chapter, "items": {item["script_item_id"]: item_tree(item) for item in chapter["items"]}}
            for chapter in script["chapters"]
        }}

    return {host: {**scope, "scripts": {script["script_id"]: script_tree(script) for script in scope["scripts"]}}
            for host, scope in projects.items()}


def script_changes(previous: dict, current: dict) -> list[dict]:
    return _diff(_indexed(previous), _indexed(current)) if previous != current else []


def script_resource(previous: dict | None, current: dict) -> dict:
    return {"projects": current, "changes": script_changes(previous, current) if previous is not None else []}


def compare_scripts(previous: dict | None, current: dict, full: bool) -> dict | None:
    if full or (previous is None and any(scope["scripts"] for scope in current.values())):
        return {"kind": "snapshot", "projects": current}
    has_scripts = any(scope["scripts"] for projects in (previous or {}, current) for scope in projects.values())
    changes = script_changes(previous, current) if previous is not None and has_scripts else []
    return {"kind": "changes", "changes": changes} if changes else None


def script_plan_changed(update: dict) -> bool:
    return update["kind"] == "snapshot" or any(
        len(change["path"]) != 8 or change["path"][-1] not in {"audio_element_ids", "other_element_ids"}
        for change in update["changes"]
    )


class ScriptContext:
    def __init__(self, check: ToolCheck) -> None:
        self.check = check

    def remember_write(self, baseline: dict | None, result: dict, *, created: bool) -> None:
        """记录 Agent 自己已经拿到的脚本结果。"""
        host = result.get("project_type")
        if baseline is None or self.check.delivered is not baseline or host not in baseline:
            return
        scope = baseline[host]
        if scope["project_id"] != result.get("project_id"):
            return
        script_id = result["script_id"]
        script = {key: value for key, value in result.items() if key != "script_item_id"}
        scripts = [item if item["script_id"] != script_id else script for item in scope["scripts"]]
        if created:
            scripts = [script, *(item for item in scripts if item["script_id"] != script_id)]
        self.check.delivered = {**baseline, host: {**scope, "scripts": scripts,
                                                 "script_id": script_id if created else scope["script_id"]}}

    def remember_layout(self, baseline: dict | None, result: dict) -> None:
        if baseline is None or self.check.delivered is not baseline:
            return
        scene = result["scene_layout"]
        scene_id = scene["scene_layout_id"]

        def update_item(item: dict) -> dict:
            if item["script_item_id"] == result["script_item_id"] or item.get("scene_layout_id") == scene_id:
                return {**item, "scene_layout_id": scene_id, "scene_layout": scene}
            return item

        self.check.delivered = {
            host: {**scope, "scripts": [
                {**script, "chapters": [
                    {**chapter, "items": [update_item(item) for item in chapter["items"]]}
                    for chapter in script["chapters"]
                ]}
                for script in scope["scripts"]
            ]}
            for host, scope in baseline.items()
        }
