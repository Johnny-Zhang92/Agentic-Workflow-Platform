"""ARP-Lite 平台 API（FastAPI）。

端点与契约冻结 §11（事件）与架构文档 §9.3（API）保持一致。
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from core.artifact_store import ArtifactStore
from core.contracts import PLUGIN_IDS, ArtifactStatus
from core.contracts import new_id
from core.db import Approval, ArtifactRow, Project, RevisionRow, Run, StageRun, make_session_factory, utcnow
from core.events import EventBus
from core.model_gateway import ModelGateway
from core.orchestrator import ResearchOrchestrator
from core.plugin_registry import PluginRegistry
from core.plugin_runtime import PluginRuntime
from core.runner_client import RunnerClient
from core.settings import get_settings

settings = get_settings()
SessionLocal = make_session_factory(settings.database_url)
artifacts = ArtifactStore(settings, SessionLocal)
events = EventBus(SessionLocal)
models = ModelGateway(settings)
runner = RunnerClient(settings, SessionLocal)
registry = PluginRegistry(settings, SessionLocal)
runtime = PluginRuntime(settings, SessionLocal, artifacts, events, models, runner)
orchestrator = ResearchOrchestrator(settings, registry, runtime, events, SessionLocal, artifacts)

app = FastAPI(title="ARP-Lite Platform", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    registry.load_all()
    Path(settings.artifact_root).mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------- 模型
class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    idea: str = ""
    background: str = ""


class ApprovalIn(BaseModel):
    stage: str
    decision: str
    note: str = ""


# --------------------------------------------------------------------- 序列化
def _project(project: Project) -> dict:
    return {
        "project_id": project.id,
        "name": project.name,
        "idea": project.idea,
        "background": project.background,
        "status": project.status,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
    }


def _run(run: Run) -> dict:
    with SessionLocal() as session:
        stages = list(
            session.scalars(
                select(StageRun).where(StageRun.run_id == run.id).order_by(StageRun.started_at)
            )
        )
        artifacts_count = len(
            list(session.scalars(select(ArtifactRow).where(ArtifactRow.run_id == run.id)))
        )
    return {
        "run_id": run.id,
        "project_id": run.project_id,
        "status": run.status,
        "current_stage": run.current_stage,
        "revision_round": run.revision_round,
        "error": run.error,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
        "stages": [
            {
                "stage_id": row.id,
                "stage": row.stage,
                "plugin_id": row.plugin_id,
                "plugin_version": row.plugin_version,
                "status": row.status,
                "started_at": row.started_at,
                "finished_at": row.finished_at,
            }
            for row in stages
        ],
        "artifact_count": artifacts_count,
    }


def _artifact(row: ArtifactRow, *, with_content: bool = False) -> dict:
    data = row.to_ref()
    data["run_id"] = row.run_id
    data["filename"] = Path(row.relative_path).name
    if with_content:
        data["content"] = artifacts.read_text(row)
    return data


# --------------------------------------------------------------------- 项目
@app.post("/api/v1/projects")
def create_project(payload: ProjectCreate) -> dict:
    with SessionLocal() as session:
        project = Project(
            id=new_id("proj"),
            name=payload.name,
            idea=payload.idea,
            background=payload.background,
            status="CREATED",
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        session.add(project)
        session.commit()
        return _project(project)


@app.get("/api/v1/projects")
def list_projects() -> list[dict]:
    with SessionLocal() as session:
        projects = list(session.scalars(select(Project).order_by(Project.created_at.desc())))
        return [_project(item) for item in projects]


@app.get("/api/v1/projects/{project_id}")
def get_project(project_id: str) -> dict:
    with SessionLocal() as session:
        project = session.get(Project, project_id)
        if project is None:
            raise HTTPException(404, "项目不存在")
        runs = list(
            session.scalars(select(Run).where(Run.project_id == project_id).order_by(Run.created_at))
        )
        revisions = list(
            session.scalars(select(RevisionRow).where(RevisionRow.project_id == project_id))
        )
    return {**_project(project), "runs": [_run(item) for item in runs], "revisions": [r.to_dict() for r in revisions]}


@app.post("/api/v1/projects/{project_id}/runs")
def start_run(project_id: str) -> dict:
    try:
        run_id = orchestrator.start(project_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc
    with SessionLocal() as session:
        run = session.get(Run, run_id)
        return _run(run)


# --------------------------------------------------------------------- 运行
@app.get("/api/v1/runs/{run_id}")
def get_run(run_id: str) -> dict:
    with SessionLocal() as session:
        run = session.get(Run, run_id)
        if run is None:
            raise HTTPException(404, "运行不存在")
        return _run(run)


@app.post("/api/v1/runs/{run_id}/approvals")
def approve(run_id: str, payload: ApprovalIn) -> dict:
    try:
        return orchestrator.approve(run_id, payload.stage.upper(), payload.decision, payload.note)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/v1/runs/{run_id}/approvals")
def list_approvals(run_id: str) -> list[dict]:
    with SessionLocal() as session:
        rows = list(session.scalars(select(Approval).where(Approval.run_id == run_id)))
        return [
            {
                "approval_id": row.approval_id,
                "stage": row.stage,
                "decision": row.decision,
                "note": row.note,
                "created_at": row.created_at,
            }
            for row in rows
        ]


@app.post("/api/v1/runs/{run_id}/cancel")
def cancel_run(run_id: str) -> dict:
    with SessionLocal() as session:
        run = session.get(Run, run_id)
        if run is None:
            raise HTTPException(404, "运行不存在")
        run.status = "CANCELLED"
        run.updated_at = utcnow()
        project = session.get(Project, run.project_id)
        if project:
            project.status = "CANCELLED"
        session.commit()
    events.emit("run.failed", project_id=run.project_id, run_id=run_id, payload={"reason": "user cancelled"})
    return {"run_id": run_id, "status": "CANCELLED"}


# --------------------------------------------------------------------- 事件 / SSE
@app.get("/api/v1/runs/{run_id}/events")
def list_events(run_id: str, after: int = Query(0, ge=0), limit: int = Query(500, le=2000)) -> list[dict]:
    return events.list_for_run(run_id, after_pk=after, limit=limit)


@app.get("/api/v1/runs/{run_id}/events/stream")
def stream_events(run_id: str, request: Request):
    def generate():
        pk = 0
        while True:
            rows = events.list_for_run(run_id, after_pk=pk, limit=100)
            for row in rows:
                pk = row["pk"]
                payload = {k: v for k, v in row.items() if k != "pk"}
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            yield ": ping\n\n"
            time.sleep(1.0)

    return StreamingResponse(generate(), media_type="text/event-stream")


# --------------------------------------------------------------------- Artifact
@app.get("/api/v1/projects/{project_id}/artifacts")
def list_artifacts(project_id: str) -> list[dict]:
    rows = artifacts.list_for_project(project_id)
    latest: dict[str, ArtifactRow] = {}
    for row in rows:
        if row.artifact_id not in latest or row.version > latest[row.artifact_id].version:
            latest[row.artifact_id] = row
    return [_artifact(row) for row in sorted(latest.values(), key=lambda r: r.created_at)]


@app.get("/api/v1/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, version: int | None = None) -> dict:
    row = artifacts.get_meta(artifact_id)
    if row is None:
        raise HTTPException(404, "Artifact 不存在")
    if version is not None:
        candidate = next((v for v in artifacts.versions(artifact_id) if v.version == version), None)
        if candidate is None:
            raise HTTPException(404, "版本不存在")
        row = candidate
    return _artifact(row, with_content=True)


class ArtifactEditIn(BaseModel):
    content: str = Field(min_length=1)
    note: str = ""


class ArtifactRewriteIn(BaseModel):
    section: str = ""
    instruction: str = Field(min_length=1)


SECTION_RE = re.compile(r"^##\s+(.+)$", re.M)


def _section_names(text: str) -> list[str]:
    return [match.group(1).strip() for match in SECTION_RE.finditer(text)]


def _replace_section_body(text: str, section: str, new_body: str) -> str:
    matches = list(SECTION_RE.finditer(text))
    index = next(
        (i for i, match in enumerate(matches) if match.group(1).strip().lower() == section.strip().lower()),
        None,
    )
    if index is None:
        raise ValueError(f"未找到小节：{section}")
    start = matches[index].end()
    end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
    return text[:start] + "\n\n" + new_body.strip() + "\n\n" + text[end:]


@app.patch("/api/v1/artifacts/{artifact_id}")
def edit_artifact(artifact_id: str, payload: ArtifactEditIn) -> dict:
    """用户编辑产物：生成新版本（不覆盖旧版本），归属为 arp.user。"""
    row = artifacts.get_meta(artifact_id)
    if row is None:
        raise HTTPException(404, "Artifact 不存在")
    ref = artifacts.put_text(
        project_id=row.project_id,
        run_id=row.run_id,
        artifact_type=row.artifact_type,
        filename=Path(row.relative_path).name,
        content=payload.content,
        plugin_id="arp.user",
        plugin_version="user-edit",
        parent_artifact_ids=[artifact_id],
        artifact_id=artifact_id,
    )
    events.emit(
        "artifact.created",
        project_id=row.project_id,
        run_id=row.run_id,
        payload={
            "artifact_id": ref.artifact_id,
            "artifact_type": ref.artifact_type,
            "version": ref.version,
            "edited_by": "user",
            "note": payload.note,
        },
    )
    return ref.model_dump()


@app.post("/api/v1/artifacts/{artifact_id}/rewrite")
def rewrite_artifact_section(artifact_id: str, payload: ArtifactRewriteIn) -> dict:
    """按小节定向重写：只替换指定 ## 小节的正文，保存为新版本。"""
    row = artifacts.get_meta(artifact_id)
    if row is None:
        raise HTTPException(404, "Artifact 不存在")
    text = artifacts.read_text(row)
    sections = _section_names(text)
    if not sections:
        raise HTTPException(400, "该产物没有二级标题（## ...），不支持定向重写")
    target = payload.section.strip() or sections[0]
    if target not in sections:
        raise HTTPException(400, f"小节不存在：{target}；可选 {sections}")
    prompt = (
        f"你是学术写作助手。请只重写下面这一节的正文，保持事实与数字与原文一致，不要编造引用。\n"
        f"小节标题：## {target}\n"
        f"用户要求：{payload.instruction}\n"
        f"当前正文：\n{_body_of(text, target)[:4000]}\n\n"
        "只输出重写后的正文（不要重复标题，不要解释）。"
    )
    try:
        rewritten = models.complete(prompt, system="你是学术写作助手，不得编造文献与实验数据。")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"模型调用失败：{exc}") from exc
    try:
        new_text = _replace_section_body(text, target, rewritten)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    ref = artifacts.put_text(
        project_id=row.project_id,
        run_id=row.run_id,
        artifact_type=row.artifact_type,
        filename=Path(row.relative_path).name,
        content=new_text,
        plugin_id="arp.user",
        plugin_version="section-rewrite",
        parent_artifact_ids=[artifact_id],
        artifact_id=artifact_id,
    )
    events.emit(
        "artifact.created",
        project_id=row.project_id,
        run_id=row.run_id,
        payload={
            "artifact_id": ref.artifact_id,
            "artifact_type": ref.artifact_type,
            "version": ref.version,
            "action": "rewrite",
            "section": target,
            "instruction": payload.instruction,
        },
    )
    return {
        "artifact_id": ref.artifact_id,
        "version": ref.version,
        "section": target,
        "content": new_text[:4000],
        "sha256": ref.sha256,
    }


def _body_of(text: str, section: str) -> str:
    matches = list(SECTION_RE.finditer(text))
    index = next(
        (i for i, match in enumerate(matches) if match.group(1).strip().lower() == section.strip().lower()),
        None,
    )
    if index is None:
        return ""
    start = matches[index].end()
    end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
    return text[start:end].strip()


@app.get("/api/v1/artifacts/{artifact_id}/versions")
def artifact_versions(artifact_id: str) -> list[dict]:
    return [_artifact(row) for row in artifacts.versions(artifact_id)]


@app.get("/api/v1/artifacts/{artifact_id}/raw")
def artifact_raw(artifact_id: str) -> PlainTextResponse:
    row = artifacts.get_meta(artifact_id)
    if row is None:
        raise HTTPException(404, "Artifact 不存在")
    return PlainTextResponse(artifacts.read_text(row), media_type=row.media_type)


# --------------------------------------------------------------------- 插件
@app.get("/api/v1/plugins")
def list_plugins() -> dict:
    health = registry.health()
    return {
        "plugins": [
            {
                "plugin_id": manifest.plugin_id,
                "display_name": manifest.display_name,
                "version": manifest.version,
                "plugin_api_version": manifest.plugin_api_version,
                "capabilities": manifest.capabilities,
                "healthy": health.get(manifest.plugin_id, None).healthy if health.get(manifest.plugin_id) else None,
                "enabled": manifest.plugin_id not in registry.disabled,
            }
            for manifest in registry.manifests()
        ],
        "invalid": registry.invalid,
        "expected": list(PLUGIN_IDS),
    }


@app.post("/api/v1/plugins/{plugin_id}/enable")
def enable_plugin(plugin_id: str) -> dict:
    try:
        manifest = registry.set_enabled(plugin_id, True)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    events.emit("plugin.reloaded", project_id="", run_id="", plugin_id=plugin_id, payload={"enabled": True})
    return {"ok": True, "plugin_id": plugin_id, "enabled": True, "version": manifest.version}


@app.post("/api/v1/plugins/{plugin_id}/disable")
def disable_plugin(plugin_id: str) -> dict:
    try:
        manifest = registry.set_enabled(plugin_id, False)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    events.emit("plugin.reloaded", project_id="", run_id="", plugin_id=plugin_id, payload={"enabled": False})
    return {"ok": True, "plugin_id": plugin_id, "enabled": False, "version": manifest.version}


@app.post("/api/v1/plugins/{plugin_id}/reload")
def reload_plugin(plugin_id: str) -> dict:
    try:
        manifest = registry.reload(plugin_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"重载失败：{type(exc).__name__}: {exc}") from exc
    events.emit(
        "plugin.reloaded",
        project_id="",
        run_id="",
        plugin_id=plugin_id,
        payload={"version": manifest.version, "entrypoint": manifest.entrypoint},
    )
    return {"ok": True, "plugin_id": plugin_id, "version": manifest.version}


@app.get("/api/v1/plugins/{plugin_id}")
def get_plugin(plugin_id: str) -> dict:
    try:
        loaded = registry.get(plugin_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {
        "manifest": loaded.manifest.model_dump(),
        "ui_contributions": loaded.manifest.ui_contributions,
    }


class PluginActionIn(BaseModel):
    project_id: str
    run_id: str | None = None
    note: str = ""
    parameters: dict = Field(default_factory=dict)


def _latest_run(project_id: str) -> Run | None:
    with SessionLocal() as session:
        return session.scalar(
            select(Run).where(Run.project_id == project_id).order_by(Run.created_at.desc())
        )


def _require_run(project_id: str, run_id: str | None) -> Run:
    if run_id:
        with SessionLocal() as session:
            run = session.get(Run, run_id)
        if run is None:
            raise HTTPException(404, "运行不存在")
        return run
    run = _latest_run(project_id)
    if run is None:
        raise HTTPException(409, "该项目还没有运行，请先启动科研流程")
    return run


@app.post("/api/v1/plugins/{plugin_id}/actions/{action_id}")
def invoke_plugin_action(plugin_id: str, action_id: str, payload: PluginActionIn) -> dict:
    """执行 Manifest 中声明的 UI action；未实现的 action 明确返回 409/501。"""
    try:
        loaded = registry.get(plugin_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    with SessionLocal() as session:
        if session.get(Project, payload.project_id) is None:
            raise HTTPException(404, "项目不存在")

    ui = loaded.manifest.ui_contributions or {}
    declared: list[str] = []
    for scope in ("workspace", "editor"):
        for item in (ui.get(scope, {}) or {}).get("actions", []) or []:
            declared.append(str(item.get("id") if isinstance(item, dict) else item))
    if action_id not in declared:
        raise HTTPException(400, f"插件 {plugin_id} 未声明 action：{action_id}；已声明 {declared}")

    detail: dict = {}
    try:
        if action_id == "start_idea_audit":
            run = _latest_run(payload.project_id)
            if run and run.status not in {"COMPLETED", "CANCELLED", "FAILED_TERMINAL"}:
                raise HTTPException(409, f"项目已有进行中的运行：{run.status}")
            run_id = orchestrator.start(payload.project_id)
            detail = {"run_id": run_id, "detail": "已启动科研流程（IDEA 阶段）"}
        elif action_id in {"approve_experiment_plan", "start_experiment"}:
            run = _require_run(payload.project_id, payload.run_id)
            if run.status == "WAITING_RESEARCH_APPROVAL":
                orchestrator.approve(run.id, "RESEARCH", "approve", payload.note)
                detail = {"run_id": run.id, "detail": "已确认研究方案，进入论文撰写"}
            elif run.status == "WAITING_EXPERIMENT_APPROVAL":
                orchestrator.approve(run.id, "EXPERIMENT", "approve", payload.note)
                detail = {"run_id": run.id, "detail": "已确认实验方案"}
            else:
                raise HTTPException(409, f"当前状态 {run.status} 不需要实验方案确认")
        elif action_id == "request_revision":
            run = _require_run(payload.project_id, payload.run_id)
            note = payload.note.strip() or "用户要求定向修改"
            revision_id = new_id("rev")
            with SessionLocal() as session:
                session.add(
                    RevisionRow(
                        revision_id=revision_id,
                        project_id=payload.project_id,
                        run_id=run.id,
                        source_run_id=run.id,
                        source_review_id="manual",
                        target_plugin_id="arp.writing",
                        issue_category="paper_structure",
                        severity="major",
                        description=note,
                        evidence_refs=[],
                        required_actions=[note],
                        acceptance_criteria=["修改后的章节可通过一致性检查", "复审通过"],
                        status="OPEN",
                        created_at=utcnow(),
                        updated_at=utcnow(),
                    )
                )
                session.commit()
            events.emit(
                "revision.created",
                project_id=payload.project_id,
                run_id=run.id,
                stage="WRITING",
                plugin_id="arp.writing",
                payload={"revision_id": revision_id, "target": "arp.writing", "manual": True},
            )
            detail = {"run_id": run.id, "revision_id": revision_id, "detail": "已创建人工修改任务（待下一轮返工执行）"}
        elif action_id == "resolve_review":
            run = _require_run(payload.project_id, payload.run_id)
            if run.status == "FINAL_APPROVAL":
                orchestrator.approve(run.id, "FINAL", "approve", payload.note)
                detail = {"run_id": run.id, "detail": "已确认最终论文，项目完成"}
            elif run.status in {"REVISION_REQUIRED", "REVIEW_RUNNING", "REVISION_RUNNING"}:
                raise HTTPException(409, "审稿/返工仍在进行，请等待平台完成本轮处理")
            else:
                raise HTTPException(409, f"当前状态 {run.status} 无需处理审稿意见")
        else:
            raise HTTPException(501, f"action {action_id} 已在 Manifest 声明，但 V0.1 尚未实现")
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"action 执行失败：{exc}") from exc

    events.emit(
        "plugin.action",
        project_id=payload.project_id,
        run_id=detail.get("run_id", ""),
        plugin_id=plugin_id,
        payload={"action": action_id, "note": payload.note, **detail},
    )
    return {"ok": True, "plugin_id": plugin_id, "action": action_id, **detail}


@app.get("/api/v1/revisions")
def list_revisions(project_id: str | None = None) -> list[dict]:
    with SessionLocal() as session:
        query = select(RevisionRow).order_by(RevisionRow.created_at.desc())
        if project_id:
            query = query.where(RevisionRow.project_id == project_id)
        return [row.to_dict() for row in session.scalars(query)]


@app.get("/")
def index(request: Request):
    """根路径给出导航，避免直接访问 API 端口时看到 404。"""
    host = request.headers.get("host", "127.0.0.1:8001")
    hostname = host.split(":")[0]
    return HTMLResponse(
        f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>ARP-Lite API</title>
<style>body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;max-width:720px;margin:60px auto;padding:0 20px;color:#1f2328}}
a{{color:#1d4ed8}} code{{background:#f3f4f6;padding:2px 6px;border-radius:4px}}</style>
<h1>ARP-Lite Platform API</h1>
<p>这是后端 API，不是图形界面。</p>
<ul>
  <li>图形界面（推荐）：<a href="http://{hostname}:8000/">http://{hostname}:8000/</a></li>
  <li>OpenAPI 文档：<a href="/docs">/docs</a></li>
  <li>项目列表：<a href="/api/v1/projects">/api/v1/projects</a></li>
  <li>健康检查：<a href="/healthz">/healthz</a></li>
</ul>
<p class="muted">提示：界面与 API 同源部署时，直接访问 8000 端口即可；API 直连端口为 8001。</p>
</html>"""
    )


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "plugins": len(registry.plugins), "llm_mode": models.mode}
