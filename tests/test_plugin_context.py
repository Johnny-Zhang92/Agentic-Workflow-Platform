from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from core.contracts import ArtifactRef, PluginManifest, Stage
from core.plugin_ports import PermissionDenied
from core.plugin_runtime import PluginContext


def make_ref(project_id: str, artifact_type: str, plugin: str, version: str) -> ArtifactRef:
    return ArtifactRef(
        artifact_id="art_test0001",
        project_id=project_id,
        artifact_type=artifact_type,
        version=1,
        uri=f"artifact://{project_id}/art_test0001/v1",
        relative_path=f"{project_id}/art_test0001/v1/file.md",
        sha256="a" * 64,
        media_type="text/markdown",
        size_bytes=1,
        created_by_plugin=plugin,
        created_by_version=version,
    )


class StubStore:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def put_text(self, **kwargs):
        self.calls.append(("text", kwargs))
        return make_ref(kwargs["project_id"], kwargs["artifact_type"], kwargs["plugin_id"], kwargs["plugin_version"])

    def put_bytes(self, **kwargs):
        self.calls.append(("bytes", kwargs))
        return make_ref(kwargs["project_id"], kwargs["artifact_type"], kwargs["plugin_id"], kwargs["plugin_version"])

    def get_meta(self, artifact_id: str):
        return None


class StubEvents:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def emit(self, event_type: str, **kwargs) -> None:
        self.events.append({"type": event_type, **kwargs})


class StubModels:
    def complete(self, prompt: str, *, system: str = "", json_mode: bool = False) -> str:
        return '{"ok": true}'


def make_manifest(*permissions: str) -> PluginManifest:
    return PluginManifest(
        plugin_id="arp.idea",
        display_name="Test Plugin",
        version="1.0.0",
        description="test",
        entrypoint="a.b:C",
        capabilities=["drafting"],
        permissions=list(permissions),
    )


def make_context(manifest: PluginManifest, tmp_path, store: StubStore | None = None, events: StubEvents | None = None) -> PluginContext:
    return PluginContext(
        settings=SimpleNamespace(corpus_dir=tmp_path),
        manifest=manifest,
        project_id="proj_1",
        run_id="run_1",
        stage=Stage.IDEA,
        action_id="act_1",
        artifact_store=store or StubStore(),
        event_bus=events or StubEvents(),
        model_gateway=StubModels(),
        runner=None,
        permissions=frozenset(manifest.permissions),
        deadline_utc="2026-12-09T00:00:00+00:00",
    )


def test_ports_are_exposed(tmp_path) -> None:
    ctx = make_context(make_manifest("artifact.write", "event.publish"), tmp_path)
    assert ctx.artifacts is not None
    assert ctx.events is not None
    assert ctx.models is not None
    assert ctx.literature is not None
    assert ctx.checkpoints is not None


def test_artifacts_port_delegates(tmp_path) -> None:
    store = StubStore()
    ctx = make_context(make_manifest("artifact.read", "artifact.write"), tmp_path, store=store)
    ref = ctx.artifacts.put_text("idea_audit_report", "a.md", "# hi")
    assert ref.artifact_type == "idea_audit_report"
    assert store.calls and store.calls[0][0] == "text"


def test_put_bytes_delegates(tmp_path) -> None:
    store = StubStore()
    ctx = make_context(make_manifest("artifact.write"), tmp_path, store=store)
    ref = ctx.artifacts.put_bytes("figure", "f.png", b"\x89PNG", media_type="image/png")
    assert ref.artifact_type == "figure"
    assert store.calls[0][0] == "bytes"


def test_artifact_permission_denied(tmp_path) -> None:
    ctx = make_context(make_manifest("artifact.read"), tmp_path)
    with pytest.raises(PermissionDenied):
        ctx.artifacts.put_text("idea_audit_report", "a.md", "# hi")


def test_events_port_emits(tmp_path) -> None:
    events = StubEvents()
    ctx = make_context(make_manifest("event.publish"), tmp_path, events=events)
    ctx.events.emit("agent.started", {"agent": "x"}, agent_id="x")
    assert events.events[0]["type"] == "agent.started"
    assert events.events[0]["plugin_id"] == "arp.idea"


def test_events_permission_denied(tmp_path) -> None:
    ctx = make_context(make_manifest(), tmp_path)
    with pytest.raises(PermissionDenied):
        ctx.events.emit("agent.started", {})


def test_literature_port_searches_corpus(tmp_path) -> None:
    (tmp_path / "hasselt2010.md").write_text("Double Q-learning maximization bias", encoding="utf-8")
    ctx = make_context(make_manifest("literature.search"), tmp_path)
    hits = ctx.literature.search("double q-learning", top_k=3)
    assert isinstance(hits, list)


def test_checkpoints_roundtrip(tmp_path) -> None:
    ctx = make_context(make_manifest(), tmp_path)
    cid = ctx.checkpoints.save({"done": [1, 2]})
    assert ctx.checkpoints.load(cid) == {"done": [1, 2]}


def test_model_port_complete(tmp_path) -> None:
    ctx = make_context(make_manifest("model.invoke"), tmp_path)
    assert asyncio.run(ctx.models.complete("hi")) == '{"ok": true}'


def test_legacy_methods_still_work(tmp_path) -> None:
    ctx = make_context(make_manifest("artifact.write", "event.publish"), tmp_path)
    ref = ctx.put_text("idea_audit_report", "a.md", "# hi")
    assert ref.artifact_type == "idea_audit_report"
    ctx.emit("agent.status", {"agent": "x"})
