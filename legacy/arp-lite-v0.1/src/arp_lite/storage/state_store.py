"""JSON 快照状态存储：project / run / task / approval。

工程约束：
- 快照写入使用临时文件 + 原子替换；
- 同一个 project 同时只允许一个 pipeline 写入（.lock 文件）；
- 历史 run 不允许覆盖。
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

from arp_lite.core.exceptions import ArpError, ConfigError
from arp_lite.storage.fsutil import atomic_write_json, ensure_dir, read_json


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class ProjectLocked(ArpError):
    code = "project_locked"


class StateStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        ensure_dir(self.root / "projects")

    # ------------------------------------------------------------- 路径
    def project_dir(self, project_id: str) -> Path:
        return self.root / "projects" / project_id

    def run_path(self, project_id: str, run_id: str) -> Path:
        return self.project_dir(project_id) / "runs" / f"{run_id}.json"

    def task_path(self, project_id: str, task_id: str) -> Path:
        return self.project_dir(project_id) / "tasks" / f"{task_id}.json"

    def approval_path(self, project_id: str, stage: str) -> Path:
        return self.project_dir(project_id) / "approvals" / f"{stage}.json"

    # ------------------------------------------------------------- Project
    def create_project(
        self, project_id: str, *, name: str = "", description: str = ""
    ) -> dict[str, Any]:
        path = self.project_dir(project_id) / "project.json"
        if path.exists():
            raise ArpError(f"项目已存在：{project_id}")
        project = {
            "project_id": project_id,
            "name": name or project_id,
            "description": description,
            "status": "CREATED",
            "created_at": _now(),
            "updated_at": _now(),
            "current_module": None,
            "completed_modules": [],
            "revision_round": 0,
            "last_run_id": None,
            "history": [],
        }
        atomic_write_json(path, project)
        ensure_dir(self.project_dir(project_id) / "runs")
        ensure_dir(self.project_dir(project_id) / "tasks")
        ensure_dir(self.project_dir(project_id) / "approvals")
        ensure_dir(self.project_dir(project_id) / "revisions")
        return project

    def project_exists(self, project_id: str) -> bool:
        return (self.project_dir(project_id) / "project.json").exists()

    def load_project(self, project_id: str) -> dict[str, Any]:
        path = self.project_dir(project_id) / "project.json"
        if not path.exists():
            raise ArpError(f"项目不存在：{project_id}")
        return read_json(path)

    def save_project(self, project: dict[str, Any]) -> None:
        project["updated_at"] = _now()
        atomic_write_json(self.project_dir(project["project_id"]) / "project.json", project)

    # ------------------------------------------------------------- Run
    def save_run(self, project_id: str, record: dict[str, Any]) -> Path:
        run_id = record["run_id"]
        path = self.run_path(project_id, run_id)
        if path.exists():
            raise ArpError(f"run 记录已存在，不允许覆盖：{run_id}")
        atomic_write_json(path, record)
        return path

    def update_run(self, project_id: str, run_id: str, **fields: Any) -> dict[str, Any]:
        path = self.run_path(project_id, run_id)
        if not path.exists():
            raise ArpError(f"run 记录不存在：{run_id}")
        record = read_json(path)
        record.update(fields)
        record["updated_at"] = _now()
        atomic_write_json(path, record)
        return record

    def load_run(self, project_id: str, run_id: str) -> dict[str, Any]:
        return read_json(self.run_path(project_id, run_id))

    def list_runs(self, project_id: str) -> list[dict[str, Any]]:
        run_dir = self.project_dir(project_id) / "runs"
        if not run_dir.exists():
            return []
        return [read_json(p) for p in sorted(run_dir.glob("*.json"))]

    def find_latest_run(self, project_id: str, module_id: str) -> dict[str, Any] | None:
        candidates = [r for r in self.list_runs(project_id) if r.get("module_id") == module_id]
        if not candidates:
            return None
        return max(candidates, key=lambda r: r.get("created_at", ""))

    # ------------------------------------------------------------- Task
    def save_task(self, project_id: str, task: dict[str, Any]) -> Path:
        path = self.task_path(project_id, task["task_id"])
        atomic_write_json(path, task)
        return path

    def list_tasks(self, project_id: str) -> list[dict[str, Any]]:
        task_dir = self.project_dir(project_id) / "tasks"
        if not task_dir.exists():
            return []
        return [read_json(p) for p in sorted(task_dir.glob("*.json"))]

    # --------------------------------------------------------- Approval
    def save_approval(
        self, project_id: str, stage: str, decision: str, *, note: str = ""
    ) -> dict[str, Any]:
        record = {
            "project_id": project_id,
            "stage": stage,
            "decision": decision,
            "note": note,
            "decided_at": _now(),
        }
        atomic_write_json(self.approval_path(project_id, stage), record)
        return record

    def load_approval(self, project_id: str, stage: str) -> dict[str, Any] | None:
        path = self.approval_path(project_id, stage)
        return read_json(path) if path.exists() else None

    # ------------------------------------------------------------- Lock
    @contextmanager
    def locked(self, project_id: str) -> Iterator[None]:
        lock_path = self.project_dir(project_id) / ".lock"
        ensure_dir(lock_path.parent)
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise ProjectLocked(
                f"项目 {project_id} 已有 pipeline 在运行（{lock_path.name}）。"
                "V0.1 不承诺多进程并发写同一项目。"
            ) from exc
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(f"pid={os.getpid()}\ntime={_now()}\n")
            yield
        finally:
            if lock_path.exists():
                lock_path.unlink()


def require_config_path(config: dict[str, Any], key: str) -> Path:
    try:
        return Path(config["paths"][key])
    except KeyError as exc:
        raise ConfigError(f"配置缺少 paths.{key}") from exc
