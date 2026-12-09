"""Artifact Store：文件保存、读取、哈希与版本。

布局：{artifact_dir}/{project_id}/{artifact_id}/v{n}/{filename}
      {artifact_dir}/{project_id}/{artifact_id}/metadata.json
      {artifact_dir}/_index.json       # artifact_id -> project_id

约束：不允许原地覆盖；同一 artifact_id 再写一次即产生 v(n+1)。
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from arp_lite.core.contracts import ArtifactRef, new_id
from arp_lite.core.exceptions import ArtifactError, ArtifactNotFound
from arp_lite.storage.fsutil import atomic_write_json, atomic_write_text, ensure_dir, read_json

MEDIA_TYPE_BY_SUFFIX = {
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".json": "application/json",
    ".csv": "text/csv",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".png": "image/png",
    ".pdf": "application/pdf",
    ".tex": "application/x-tex",
}


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class ArtifactStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        ensure_dir(self.root)
        self.index_path = self.root / "_index.json"
        self._index: dict[str, str] = {}
        if self.index_path.exists():
            self._index = read_json(self.index_path)

    # ------------------------------------------------------------------ 写
    async def put_text(
        self,
        project_id: str,
        artifact_type: str,
        filename: str,
        content: str,
        created_by_module: str,
        *,
        artifact_id: str | None = None,
        created_by_run: str | None = None,
        parent_artifact_id: str | None = None,
        media_type: str | None = None,
    ) -> ArtifactRef:
        return self.put_text_sync(
            project_id=project_id,
            artifact_type=artifact_type,
            filename=filename,
            content=content,
            created_by_module=created_by_module,
            artifact_id=artifact_id,
            created_by_run=created_by_run,
            parent_artifact_id=parent_artifact_id,
            media_type=media_type,
        )

    def put_text_sync(
        self,
        *,
        project_id: str,
        artifact_type: str,
        filename: str,
        content: str,
        created_by_module: str,
        artifact_id: str | None = None,
        created_by_run: str | None = None,
        parent_artifact_id: str | None = None,
        media_type: str | None = None,
    ) -> ArtifactRef:
        safe_name = PurePosixPath(filename.replace("\\", "/")).name
        if not safe_name or safe_name in {".", ".."}:
            raise ArtifactError(f"非法文件名：{filename!r}")
        payload = content.encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()

        if artifact_id is None:
            artifact_id = new_id("art")
            version = 1
            meta: dict[str, Any] = {
                "artifact_id": artifact_id,
                "project_id": project_id,
                "artifact_type": artifact_type,
                "filename": safe_name,
                "created_at": _now(),
                "versions": [],
            }
        else:
            if self._index.get(artifact_id) != project_id:
                raise ArtifactNotFound(f"artifact 不存在：{artifact_id}")
            meta = self._load_meta(project_id, artifact_id)
            version = max(v["version"] for v in meta["versions"]) + 1

        rel = f"{project_id}/{artifact_id}/v{version}/{safe_name}"
        target = self.root / rel
        ensure_dir(target.parent)
        atomic_write_text(target, content)

        media = media_type or MEDIA_TYPE_BY_SUFFIX.get(Path(safe_name).suffix.lower(), "text/plain")
        entry = {
            "version": version,
            "filename": safe_name,
            "relative_path": rel,
            "sha256": digest,
            "media_type": media,
            "size_bytes": len(payload),
            "created_by_module": created_by_module,
            "created_by_run": created_by_run,
            "parent_artifact_id": parent_artifact_id,
            "created_at": _now(),
        }
        meta["versions"].append(entry)
        atomic_write_json(self.root / project_id / artifact_id / "metadata.json", meta)
        self._index[artifact_id] = project_id
        atomic_write_json(self.index_path, self._index)

        return ArtifactRef(
            artifact_id=artifact_id,
            project_id=project_id,
            artifact_type=artifact_type,
            filename=safe_name,
            version=version,
            relative_path=rel,
            sha256=digest,
            media_type=media,
            created_by_module=created_by_module,
            created_by_run=created_by_run,
            parent_artifact_id=parent_artifact_id,
        )

    # ------------------------------------------------------------------ 读
    async def get_text(self, artifact_id: str, *, version: int | None = None) -> str:
        return self.get_path_sync(artifact_id, version=version).read_text(encoding="utf-8")

    async def get_path(self, artifact_id: str, *, version: int | None = None) -> Path:
        return self.get_path_sync(artifact_id, version=version)

    def get_path_sync(self, artifact_id: str, *, version: int | None = None) -> Path:
        project_id = self._index.get(artifact_id)
        if project_id is None:
            raise ArtifactNotFound(f"artifact 未登记：{artifact_id}")
        meta = self._load_meta(project_id, artifact_id)
        entry = self._pick_version(meta, version)
        path = self.root / entry["relative_path"]
        if not path.exists():
            raise ArtifactNotFound(f"artifact 文件缺失：{entry['relative_path']}")
        return path

    def latest_ref(self, artifact_id: str) -> ArtifactRef:
        project_id = self._index.get(artifact_id)
        if project_id is None:
            raise ArtifactNotFound(f"artifact 未登记：{artifact_id}")
        meta = self._load_meta(project_id, artifact_id)
        entry = self._pick_version(meta, None)
        return ArtifactRef(
            artifact_id=artifact_id,
            project_id=project_id,
            artifact_type=meta["artifact_type"],
            filename=entry["filename"],
            version=entry["version"],
            relative_path=entry["relative_path"],
            sha256=entry["sha256"],
            media_type=entry["media_type"],
            created_by_module=entry["created_by_module"],
            created_by_run=entry.get("created_by_run"),
            parent_artifact_id=entry.get("parent_artifact_id"),
        )

    def exists(self, artifact_id: str) -> bool:
        return artifact_id in self._index

    def rebuild_index(self) -> int:
        """扫描 metadata.json 重建 artifact_id -> project_id 索引。

        用于手工拷贝/恢复 data/artifacts 之后修复索引（否则 get_text 找不到文件）。
        """
        index: dict[str, str] = {}
        for meta_path in self.root.glob("*/*/metadata.json"):
            try:
                meta = read_json(meta_path)
            except Exception:  # noqa: BLE001
                continue
            artifact_id = meta.get("artifact_id")
            project_id = meta.get("project_id") or meta_path.parent.parent.name
            if artifact_id:
                index[str(artifact_id)] = str(project_id)
        self._index = index
        atomic_write_json(self.index_path, self._index)
        return len(index)


    def list_by_project(self, project_id: str) -> list[dict[str, Any]]:
        project_root = self.root / project_id
        if not project_root.exists():
            return []
        metas = []
        for meta_path in sorted(project_root.glob("*/metadata.json")):
            metas.append(read_json(meta_path))
        return metas

    # ------------------------------------------------------------ 内部实现
    def _load_meta(self, project_id: str, artifact_id: str) -> dict[str, Any]:
        path = self.root / project_id / artifact_id / "metadata.json"
        if not path.exists():
            raise ArtifactNotFound(f"artifact 元数据缺失：{artifact_id}")
        return read_json(path)

    @staticmethod
    def _pick_version(meta: dict[str, Any], version: int | None) -> dict[str, Any]:
        versions = meta["versions"]
        if not versions:
            raise ArtifactNotFound(f"artifact 无版本：{meta['artifact_id']}")
        if version is None:
            return max(versions, key=lambda item: item["version"])
        for entry in versions:
            if entry["version"] == version:
                return entry
        raise ArtifactNotFound(f"artifact {meta['artifact_id']} 不存在 v{version}")
