from __future__ import annotations

import pathlib

import pytest
import yaml
from pydantic import ValidationError

from core.contracts import (
    ArtifactRef,
    PluginManifest,
    PluginResult,
    PluginStatus,
    RevisionTask,
)

PLUGINS_DIR = pathlib.Path(__file__).resolve().parents[1] / "plugins"


@pytest.mark.parametrize("name", ["idea", "research", "writing", "review"])
def test_manifests_are_valid(name: str) -> None:
    raw = yaml.safe_load((PLUGINS_DIR / name / "manifest.yaml").read_text(encoding="utf-8"))
    manifest = PluginManifest(**raw)
    assert manifest.plugin_api_version == "0.2"
    assert manifest.capabilities
    assert manifest.ui_contributions


def test_manifest_rejects_unknown_plugin_id() -> None:
    with pytest.raises(ValidationError):
        PluginManifest(
            plugin_id="arp.unknown",
            display_name="x",
            version="1.0.0",
            description="x",
            entrypoint="a.b:C",
            capabilities=["drafting"],
        )


def test_manifest_rejects_unknown_capability() -> None:
    with pytest.raises(ValidationError):
        PluginManifest(
            plugin_id="arp.idea",
            display_name="x",
            version="1.0.0",
            description="x",
            entrypoint="a.b:C",
            capabilities=["hack_the_planet"],
        )


def test_artifact_ref_rejects_unsafe_path() -> None:
    with pytest.raises(ValidationError):
        ArtifactRef(
            artifact_id="art_1",
            project_id="p",
            artifact_type="manuscript",
            version=1,
            uri="artifact://p/art_1/v1",
            relative_path="../../etc/passwd",
            sha256="a" * 64,
            size_bytes=1,
            created_by_plugin="arp.writing",
            created_by_version="1.0.0",
        )


def test_artifact_ref_requires_artifact_uri() -> None:
    with pytest.raises(ValidationError):
        ArtifactRef(
            artifact_id="art_1",
            project_id="p",
            artifact_type="manuscript",
            version=1,
            uri="/tmp/file.md",
            relative_path="p/art_1/v1/file.md",
            sha256="a" * 64,
            size_bytes=1,
            created_by_plugin="arp.writing",
            created_by_version="1.0.0",
        )


def test_plugin_result_consistency_rules() -> None:
    base = dict(
        request_id="req",
        project_id="p",
        run_id="r",
        action_id="a",
        plugin_id="arp.idea",
    )
    with pytest.raises(ValidationError):
        PluginResult(**base, status=PluginStatus.NEEDS_USER_INPUT)
    with pytest.raises(ValidationError):
        PluginResult(**base, status=PluginStatus.FAILED)
    with pytest.raises(ValidationError):
        PluginResult(**base, status=PluginStatus.COMPLETED, error_message="bad")
    ok = PluginResult(**base, status=PluginStatus.COMPLETED, summary="ok")
    assert ok.status is PluginStatus.COMPLETED


def test_revision_task_accepts_valid_plugin_target() -> None:
    task = RevisionTask(
        project_id="p",
        source_run_id="r",
        target_plugin_id="arp.research",
        issue_category="method_error",
        severity="major",
        description="x",
        required_actions=["fix"],
        acceptance_criteria=["done"],
    )
    assert task.status.value == "OPEN"


def test_revision_task_rejects_non_plugin_target() -> None:
    with pytest.raises(ValidationError):
        RevisionTask(
            project_id="p",
            source_run_id="r",
            target_plugin_id="RESEARCH",
            issue_category="method_error",
            severity="major",
            description="x",
            required_actions=["fix"],
            acceptance_criteria=["done"],
        )
