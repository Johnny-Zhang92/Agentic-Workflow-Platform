from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from arp_lite.core.exceptions import ArtifactNotFound
from arp_lite.storage.artifact_store import ArtifactStore


@pytest.fixture()
def store(tmp_path: Path) -> ArtifactStore:
    return ArtifactStore(tmp_path / "artifacts")


async def test_put_and_read_text(store: ArtifactStore) -> None:
    ref = await store.put_text(
        project_id="p1",
        artifact_type="MANUSCRIPT",
        filename="manuscript.md",
        content="# hello",
        created_by_module="WRITING",
    )
    assert ref.version == 1
    assert ref.sha256 == hashlib.sha256(b"# hello").hexdigest()
    assert await store.get_text(ref.artifact_id) == "# hello"
    assert store.exists(ref.artifact_id)


async def test_new_version_does_not_overwrite(store: ArtifactStore) -> None:
    first = await store.put_text(
        project_id="p1",
        artifact_type="MANUSCRIPT",
        filename="manuscript.md",
        content="v1",
        created_by_module="WRITING",
    )
    second = await store.put_text(
        project_id="p1",
        artifact_type="MANUSCRIPT",
        filename="manuscript.md",
        content="v2",
        created_by_module="WRITING",
        artifact_id=first.artifact_id,
        parent_artifact_id=first.artifact_id,
    )
    assert second.version == 2
    assert await store.get_text(first.artifact_id, version=1) == "v1"
    assert await store.get_text(first.artifact_id, version=2) == "v2"
    assert store.get_path_sync(first.artifact_id, version=1) != store.get_path_sync(first.artifact_id, version=2)


async def test_unknown_artifact_raises(store: ArtifactStore) -> None:
    with pytest.raises(ArtifactNotFound):
        await store.get_text("art_missing")


async def test_filename_is_sanitized(store: ArtifactStore) -> None:
    ref = await store.put_text(
        project_id="p1",
        artifact_type="RAW_DATA",
        filename="../../evil.txt",
        content="x",
        created_by_module="RESEARCH",
    )
    assert ref.filename == "evil.txt"
    assert ".." not in ref.relative_path
