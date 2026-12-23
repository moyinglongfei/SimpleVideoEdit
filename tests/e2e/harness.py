"""E2E 测试隔离夹具与基于 `tools.runtime.dispatch.dispatch` 的工具调用器。"""

from __future__ import annotations

import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import database.connection as db_conn
from model.pr_project import ProjectEditArgs
from tools.runtime.dispatch import AE_PROJECT_EDITS, TOOLS, dispatch

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECTS_ROOT = REPO_ROOT / "projects"
ARTIFACTS_ROOT = REPO_ROOT / "tests" / "artifacts"


@dataclass
class ToolRunner:
    """直接通过 `tools.runtime.dispatch.dispatch` 调用注册工具，并维护 PR/AE 乐观锁版本。"""

    pr_versions: dict[str, int] = field(default_factory=dict)
    ae_versions: dict[str, int] = field(default_factory=dict)
    pr_project_id: str | None = None
    ae_project_id: str | None = None
    call_log: list[dict[str, Any]] = field(default_factory=list)

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        tool = TOOLS[name]
        args = tool.INPUT_MODEL.model_validate(arguments or {})

        expected_version: int | None = None
        if name in AE_PROJECT_EDITS:
            pid = getattr(args, "project_id", None) or self.ae_project_id
            if pid and pid in self.ae_versions:
                expected_version = self.ae_versions[pid]
        elif isinstance(args, ProjectEditArgs):
            pid = getattr(args, "project_id", None) or self.pr_project_id
            if pid and pid in self.pr_versions:
                expected_version = self.pr_versions[pid]

        result = dispatch(name, args, expected_version=expected_version, include_changes=False)
        self._track_state(name, result)
        self.call_log.append({"tool": name, "ok": True})
        return result

    def _track_state(self, name: str, result: dict[str, Any]) -> None:
        if not isinstance(result, dict):
            return
        pid = result.get("project_id")
        version = result.get("edit_version")
        if name.startswith("ae_") or name in AE_PROJECT_EDITS or name in {"create_composition", "switch_composition"}:
            if isinstance(pid, str):
                if name in {"ae_open_project", "ae_create_project", "ae_read_project"} or result.get("workspace_switched"):
                    self.ae_project_id = pid
                if isinstance(version, int):
                    self.ae_versions[pid] = version
            if name in {"ae_close_project", "delete_project"} and isinstance(pid, str):
                self.ae_versions.pop(pid, None)
        else:
            if isinstance(pid, str):
                if name in {"pr_open_project", "pr_create_project", "pr_read_project", "switch_project"} or result.get("workspace_switched"):
                    self.pr_project_id = pid
                if isinstance(version, int):
                    self.pr_versions[pid] = version


@dataclass
class E2EEnvironment:
    """隔离的临时 SQLite、测试工程根目录与对比产物输出目录。"""

    run_id: str
    db_path: Path
    project_dir: Path
    pr_project_name: str
    pr_project_dir: Path
    artifact_dir: Path
    runner: ToolRunner
    keep_files: bool = False


@contextmanager
def isolated_e2e_env(*, prefix: str = "neko", keep_files: bool = False):
    """创建不污染用户主库与工作间的 E2E 隔离环境。"""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_id = f"{prefix}-{stamp}-{uuid4().hex[:6]}"
    project_dir = PROJECTS_ROOT / f"_e2e_ae_{run_id}"
    pr_project_name = f"_e2e_pr_{run_id}"
    pr_project_dir = PROJECTS_ROOT / pr_project_name
    artifact_dir = ARTIFACTS_ROOT / run_id
    project_dir.mkdir(parents=True, exist_ok=True)
    artifact_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f"sve-e2e-db-{run_id}-") as db_tmp:
        db_path = Path(db_tmp) / "e2e_test.sqlite3"
        with patch.object(db_conn, "DATABASE_PATH", db_path):
            db_conn.initialize_database()
            env = E2EEnvironment(
                run_id=run_id,
                db_path=db_path,
                project_dir=project_dir,
                pr_project_name=pr_project_name,
                pr_project_dir=pr_project_dir,
                artifact_dir=artifact_dir,
                runner=ToolRunner(),
                keep_files=keep_files,
            )
            try:
                yield env
            finally:
                if not keep_files:
                    shutil.rmtree(project_dir, ignore_errors=True)
                    shutil.rmtree(pr_project_dir, ignore_errors=True)
