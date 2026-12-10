"""Artifact Store：文件写入 + sha256 + 版本 + 数据库元数据。"""

from __future__ import annotations

import hashlib
import mimetypes
import os
import tempfile
from pathlib import Path

from sqlalchemy import func, select

from core.contracts import ArtifactRef, ArtifactStatus, new_id
from core.db import ArtifactRow, utcnow
from core.settings import Settings


class ArtifactStore:
    def __init__(self, settings: Settings, session_factory) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.root = settings.artifact_root
        self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ 写
    def put_text(
        self,
        *,
        project_id: str,
        run_id: str,
        artifact_type: str,
        filename: str,
        content: str,
        plugin_id: str,
        plugin_version: str,
        media_type: str | None = None,
        parent_artifact_ids: list[str] | None = None,
        artifact_id: str | None = None,
        status: ArtifactStatus = ArtifactStatus.DRAFT,
    ) -> ArtifactRef:
        return self._put(
            project_id=project_id,
            run_id=run_id,
            artifact_type=artifact_type,
            filename=filename,
            payload=content.encode("utf-8"),
            plugin_id=plugin_id,
            plugin_version=plugin_version,
            media_type=media_type,
            parent_artifact_ids=parent_artifact_ids,
            artifact_id=artifact_id,
            status=status,
        )

    def put_bytes(
        self,
        *,
        project_id: str,
        run_id: str,
        artifact_type: str,
        filename: str,
        content: bytes,
        plugin_id: str,
        plugin_version: str,
        media_type: str = "application/octet-stream",
        parent_artifact_ids: list[str] | None = None,
        artifact_id: str | None = None,
        status: ArtifactStatus = ArtifactStatus.DRAFT,
    ) -> ArtifactRef:
        """写入二进制产物（CSV/PNG/PDF/ZIP）。契约 §3.4 `ArtifactStorePort.put_bytes`。"""
        return self._put(
            project_id=project_id,
            run_id=run_id,
            artifact_type=artifact_type,
            filename=filename,
            payload=content,
            plugin_id=plugin_id,
            plugin_version=plugin_version,
            media_type=media_type,
            parent_artifact_ids=parent_artifact_ids,
            artifact_id=artifact_id,
            status=status,
        )

    def _put(
        self,
        *,
        project_id: str,
        run_id: str,
        artifact_type: str,
        filename: str,
        payload: bytes,
        plugin_id: str,
        plugin_version: str,
        media_type: str | None,
        parent_artifact_ids: list[str] | None,
        artifact_id: str | None,
        status: ArtifactStatus,
    ) -> ArtifactRef:
        safe_name = Path(filename).name or "artifact.txt"
        digest = hashlib.sha256(payload).hexdigest()
        with self.session_factory() as session:
            if artifact_id:
                current = session.scalar(
                    select(func.max(ArtifactRow.version)).where(
                        ArtifactRow.artifact_id == artifact_id
                    )
                )
                version = int(current or 0) + 1
            else:
                artifact_id = new_id("art")
                version = 1
            relative = f"{project_id}/{artifact_id}/v{version}/{safe_name}"
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".tmp-")
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
            os.replace(tmp, target)

            media = media_type or mimetypes.guess_type(safe_name)[0] or "text/plain"
            row = ArtifactRow(
                artifact_id=artifact_id,
                project_id=project_id,
                run_id=run_id,
                artifact_type=artifact_type,
                version=version,
                uri=f"artifact://{project_id}/{artifact_id}/v{version}",
                relative_path=relative,
                sha256=digest,
                media_type=media,
                size_bytes=len(payload),
                created_by_plugin=plugin_id,
                created_by_version=plugin_version,
                parent_artifact_ids=parent_artifact_ids or [],
                status=status.value,
                created_at=utcnow(),
            )
            session.add(row)
            session.commit()
            return ArtifactRef(**row.to_ref())

    # ------------------------------------------------------------------ 读
    def get_meta(self, artifact_id: str) -> ArtifactRow | None:
        with self.session_factory() as session:
            return session.scalar(
                select(ArtifactRow)
                .where(ArtifactRow.artifact_id == artifact_id)
                .order_by(ArtifactRow.version.desc())
            )

    def list_for_project(self, project_id: str) -> list[ArtifactRow]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(ArtifactRow)
                    .where(ArtifactRow.project_id == project_id)
                    .order_by(ArtifactRow.created_at)
                )
            )

    def versions(self, artifact_id: str) -> list[ArtifactRow]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(ArtifactRow)
                    .where(ArtifactRow.artifact_id == artifact_id)
                    .order_by(ArtifactRow.version)
                )
            )

    def read_text(self, row: ArtifactRow, max_chars: int = 200_000) -> str:
        path = self.root / row.relative_path
        return path.read_text(encoding="utf-8", errors="replace")[:max_chars]

    def absolute_path(self, row: ArtifactRow) -> Path:
        return self.root / row.relative_path

    def approve_drafts(self, project_id: str, artifact_ids: list[str]) -> int:
        """审批通过时把相关 DRAFT 置为 APPROVED（不改文件）。"""
        if not artifact_ids:
            return 0
        with self.session_factory() as session:
            rows = list(
                session.scalars(
                    select(ArtifactRow).where(
                        ArtifactRow.project_id == project_id,
                        ArtifactRow.artifact_id.in_(artifact_ids),
                    )
                )
            )
            for row in rows:
                if row.status == ArtifactStatus.DRAFT.value:
                    row.status = ArtifactStatus.APPROVED.value
            session.commit()
            return len(rows)
