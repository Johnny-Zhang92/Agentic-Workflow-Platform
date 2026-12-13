"""ARP-Lite 平台 API（FastAPI）。

端点与契约冻结 §11（事件）与架构文档 §9.3（API）保持一致。
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from core.artifact_store import ArtifactStore
from core.contracts import PLUGIN_IDS, ArtifactStatus
from core.contracts import new_id
from core.db import (
    Approval,
    ArtifactRow,
    Project,
    RevisionRow,
    Run,
    StageRun,
    UploadedFile,
    make_session_factory,
    utcnow,
)
from core.events import EventBus
from core.maf_workflow import MAF_VERSION, MafIdeaWorkflow
from core.model_gateway import ModelGateway
from core.orchestrator import ResearchOrchestrator
from core.plugin_bridge import RunContext, build_plugin_handlers
from core.plugin_registry import PluginRegistry
from core.plugin_runtime import PluginRuntime
from core.runner_client import RunnerClient
from core.runs import RunManagerError, WorkflowRunManager
from core.settings import get_settings
from core.spec_handlers import build_handlers as build_spec_handlers
from core.spec_registry import SpecRegistry
from core.workflow_spec import WorkflowSpec

settings = get_settings()
SessionLocal = make_session_factory(settings.database_url)
artifacts = ArtifactStore(settings, SessionLocal)
events = EventBus(SessionLocal)
models = ModelGateway(settings)
runner = RunnerClient(settings, SessionLocal)
registry = PluginRegistry(settings, SessionLocal)
runtime = PluginRuntime(settings, SessionLocal, artifacts, events, models, runner)
orchestrator = ResearchOrchestrator(settings, registry, runtime, events, SessionLocal, artifacts)
maf_workflow = MafIdeaWorkflow(
    session_factory=SessionLocal,
    events=events,
    artifact_store=artifacts,
    gateway=models,
    model_name=settings.model_name,
)
def _handlers_for(spec: WorkflowSpec, context: RunContext):
    """agent 节点走 Model Gateway；plugin 节点桥接到既有插件运行时。"""
    handlers = dict(build_spec_handlers(spec, models))
    handlers.update(build_plugin_handlers(spec, context, runtime=runtime, registry=registry))
    return handlers


run_manager = WorkflowRunManager(
    SessionLocal,
    events,
    checkpoint_root=Path(settings.artifact_root).parent / "checkpoints",
    handlers_for=_handlers_for,
    artifact_store=artifacts,
)
spec_registry = SpecRegistry(SessionLocal)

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
    spec_registry.seed_demo()
    Path(settings.artifact_root).mkdir(parents=True, exist_ok=True)
    recovered = orchestrator.recover_orphans()
    if recovered:
        print(f"[startup] recovered {recovered} orphaned run(s) -> FAILED_RETRYABLE", flush=True)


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


@app.post("/api/v1/runs/{run_id}/pause")
def pause_run(run_id: str) -> dict:
    """暂停运行（契约 §12：记录 paused_from）。"""
    try:
        return orchestrator.pause(run_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/v1/runs/{run_id}/resume")
def resume_run(run_id: str) -> dict:
    """恢复到 paused_from（契约 §12）。"""
    try:
        return orchestrator.resume(run_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/v1/runs/{run_id}/retry")
def retry_run(run_id: str) -> dict:
    """FAILED_RETRYABLE → 从失败阶段重跑，最多 3 次（契约 §12）。"""
    try:
        return orchestrator.retry(run_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/v1/runs/{run_id}/cancel")
def cancel_run(run_id: str) -> dict:
    """协作式取消：置位信号，执行线程在下一个阶段边界停止。"""
    try:
        return orchestrator.cancel(run_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc


# --------------------------------------------------------------------- MAF 多 Agent 工作流
class MafRunIn(BaseModel):
    idea: str = Field(min_length=1, max_length=4000)
    background: str = ""


@app.get("/api/v1/maf-runtime")
def maf_runtime() -> dict:
    """前端调用前先确认 MAF 可用，并拿到 Agent 花名册。"""
    return {
        "maf_version": MAF_VERSION,
        "workflow": "maf.idea_brief",
        "parallel_agents": len(maf_workflow.roster()) - 1,
        "agents": maf_workflow.roster(),
        "llm_mode": models.mode,
    }


@app.post("/api/v1/projects/{project_id}/maf-runs")
def start_maf_run(project_id: str, payload: MafRunIn) -> dict:
    """Workspace 输入 Idea → 三个专业 Agent 并行分析 → 汇总为 Research Editor 可编辑的 Artifact。"""
    with SessionLocal() as session:
        project = session.get(Project, project_id)
        if project is None:
            raise HTTPException(404, "项目不存在")
    running = maf_workflow.latest_for_project(project_id)
    if running and running["status"] == "RUNNING":
        raise HTTPException(409, f"该项目已有运行中的多 Agent 工作流：{running['maf_run_id']}")
    return maf_workflow.start(
        project_id,
        payload.idea.strip(),
        payload.background.strip() or (project.background or ""),
    )


@app.get("/api/v1/projects/{project_id}/maf-runs")
def list_maf_runs(project_id: str, limit: int = Query(20, ge=1, le=100)) -> list[dict]:
    return maf_workflow.list_for_project(project_id, limit=limit)


@app.get("/api/v1/maf-runs/{maf_run_id}")
def get_maf_run(maf_run_id: str) -> dict:
    run = maf_workflow.snapshot(maf_run_id)
    if run is None:
        raise HTTPException(404, "多 Agent 运行不存在")
    return run


# --------------------------------------------------------------------- Workflow Spec Registry
class WorkflowSpecIn(BaseModel):
    spec: dict


@app.get("/api/v1/workflow-specs")
def list_workflow_specs() -> list[dict]:
    return spec_registry.list()


@app.get("/api/v1/workflow-specs/{spec_id}")
def get_workflow_spec(spec_id: str) -> dict:
    spec = spec_registry.get(spec_id)
    if spec is None:
        raise HTTPException(404, "Workflow Spec 不存在")
    return spec


@app.post("/api/v1/workflow-specs")
def upsert_workflow_spec(payload: WorkflowSpecIn) -> dict:
    try:
        spec = WorkflowSpec.model_validate(payload.spec)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Workflow Spec 非法：{exc}") from exc
    return spec_registry.upsert(spec)


# --------------------------------------------------------------------- Workflow Spec 运行
class WorkflowRunIn(BaseModel):
    spec: dict | None = None
    spec_id: str | None = None
    input: dict = Field(default_factory=dict)


class WorkflowApprovalIn(BaseModel):
    request_id: str
    decision: str = "approve"
    note: str = ""


@app.post("/api/v1/projects/{project_id}/workflow-runs")
def start_workflow_run(project_id: str, payload: WorkflowRunIn) -> dict:
    """按 Workflow Spec 启动一次运行；门禁会让它停在 WAITING_APPROVAL。"""
    with SessionLocal() as session:
        if session.get(Project, project_id) is None:
            raise HTTPException(404, "项目不存在")
    raw: dict
    if payload.spec is not None:
        raw = payload.spec
    elif payload.spec_id:
        stored = spec_registry.get(payload.spec_id)
        if stored is None:
            raise HTTPException(404, f"Workflow Spec 不存在：{payload.spec_id}")
        raw = stored["spec"]
    else:
        raise HTTPException(400, "需要 spec 或 spec_id")
    try:
        spec = WorkflowSpec.model_validate(raw)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Workflow Spec 非法：{exc}") from exc
    try:
        return run_manager.start(project_id, spec, payload.input)
    except RunManagerError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/v1/projects/{project_id}/workflow-runs")
def list_workflow_runs(project_id: str, limit: int = Query(20, ge=1, le=100)) -> list[dict]:
    return run_manager.list_for_project(project_id, limit=limit)


@app.get("/api/v1/workflow-runs/{run_id}")
def get_workflow_run(run_id: str) -> dict:
    run = run_manager.get(run_id)
    if run is None:
        raise HTTPException(404, "运行不存在")
    return run


@app.post("/api/v1/workflow-runs/{run_id}/approvals")
def approve_workflow_run(run_id: str, payload: WorkflowApprovalIn) -> dict:
    """批准或驳回门禁；恢复从 checkpoint 续跑，进程重启后同样有效。"""
    if payload.decision not in {"approve", "reject"}:
        raise HTTPException(400, "decision 只能是 approve / reject")
    try:
        return run_manager.approve(run_id, payload.request_id, payload.decision == "approve")
    except RunManagerError as exc:
        raise HTTPException(409, str(exc)) from exc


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
@app.post("/api/v1/projects/{project_id}/uploads")
async def upload_project_file(project_id: str, file: UploadFile = File(...)) -> dict:
    """上传研究材料（契约 §9.3）；落盘 + 记录哈希，不进 Artifact Store。"""
    with SessionLocal() as session:
        if session.get(Project, project_id) is None:
            raise HTTPException(404, "项目不存在")
    data = await file.read()
    if not data:
        raise HTTPException(400, "空文件")
    digest = hashlib.sha256(data).hexdigest()
    upload_id = new_id("upl")
    safe_name = Path(file.filename or "upload.bin").name
    relative = f"{project_id}/{upload_id}/{safe_name}"
    target = Path(settings.upload_root) / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    media = file.content_type or "application/octet-stream"
    with SessionLocal() as session:
        session.add(
            UploadedFile(
                upload_id=upload_id,
                project_id=project_id,
                filename=safe_name,
                relative_path=relative,
                sha256=digest,
                size_bytes=len(data),
                media_type=media,
                created_at=utcnow(),
            )
        )
        session.commit()
    return {
        "upload_id": upload_id,
        "filename": safe_name,
        "size_bytes": len(data),
        "sha256": digest,
        "media_type": media,
    }


@app.get("/api/v1/projects/{project_id}/uploads")
def list_project_uploads(project_id: str) -> list[dict]:
    with SessionLocal() as session:
        rows = session.scalars(
            select(UploadedFile)
            .where(UploadedFile.project_id == project_id)
            .order_by(UploadedFile.created_at)
        ).all()
    return [
        {
            "upload_id": row.upload_id,
            "filename": row.filename,
            "size_bytes": row.size_bytes,
            "sha256": row.sha256,
            "media_type": row.media_type,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@app.get("/api/v1/projects/{project_id}/export")
def export_project(project_id: str, format: str = Query("md")) -> Response:
    """导出 Markdown（契约 §9.3）；V0.2 只保证 md。"""
    if format.lower() != "md":
        raise HTTPException(400, "V0.2 仅支持 format=md")
    rows = artifacts.list_for_project(project_id)
    if not rows:
        raise HTTPException(409, "项目暂无产物可导出")
    ordered = sorted(
        rows, key=lambda row: (row.artifact_type != "manuscript", row.artifact_type, row.version)
    )
    chunks: list[str] = []
    for row in ordered:
        try:
            body = artifacts.read_text(row)
        except Exception:  # noqa: BLE001
            continue
        chunks.append(f"## {row.artifact_type} · v{row.version}\n\n{body}")
    if not chunks:
        raise HTTPException(409, "产物内容为空")
    text = f"# {project_id}\n\n" + "\n\n---\n\n".join(chunks) + "\n"
    return Response(
        content=text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{project_id}.md"'},
    )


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


ACTION_KINDS: dict[str, dict] = {
    "start_stage": {"available": True, "endpoint": "POST /api/v1/projects/{project_id}/runs"},
    "approve_gate": {"available": True, "endpoint": "POST /api/v1/runs/{run_id}/approvals"},
    "reject_gate": {"available": True, "endpoint": "POST /api/v1/runs/{run_id}/approvals"},
    "request_revision": {
        "available": True,
        "endpoint": "POST /api/v1/artifacts/{artifact_id}/rewrite",
    },
    "rerun_experiment": {
        "available": False,
        "endpoint": None,
        "reason": "V0.2 尚未实现实验重跑端点（D-11）",
    },
    "export": {
        "available": False,
        "endpoint": None,
        "reason": "V0.2 仅规划 Markdown 导出，端点待补（D-11）",
    },
}


def _declared_actions(manifest) -> list[dict]:
    """把 Manifest 的 workspace/editor actions 归一化成可枚举的列表。"""
    ui = manifest.ui_contributions or {}
    items: list[dict] = []
    for scope in ("workspace", "editor"):
        for raw in (ui.get(scope) or {}).get("actions") or []:
            if isinstance(raw, dict):
                items.append(
                    {
                        "id": str(raw.get("id") or ""),
                        "label": str(raw.get("label") or raw.get("id") or ""),
                        "action_kind": raw.get("action_kind"),
                        "scope": scope,
                    }
                )
            else:
                items.append({"id": str(raw), "label": str(raw), "action_kind": None, "scope": scope})
    return items


@app.get("/api/v1/plugins/{plugin_id}/actions")
def list_plugin_actions(plugin_id: str) -> dict:
    """契约 §6.3：列出插件声明的受控 action 及其可用性。"""
    try:
        loaded = registry.get(plugin_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    actions: list[dict] = []
    for item in _declared_actions(loaded.manifest):
        spec = ACTION_KINDS.get(
            str(item.get("action_kind")),
            {
                "available": False,
                "endpoint": None,
                "reason": "未声明 action_kind（契约 §6.3 要求）",
            },
        )
        actions.append({**item, **spec})
    return {"plugin_id": plugin_id, "actions": actions}


SCHEMA_ALLOWED_TYPES = {"string", "number", "integer", "boolean", "array", "null"}


def _resolve_schema(manifest, schema_name: str):
    """先查 core.contracts，再查插件包内的 schemas 模块（契约 §6.4）。"""
    import importlib

    import core.contracts as contracts

    if hasattr(contracts, schema_name):
        return getattr(contracts, schema_name)
    module = manifest.entrypoint.split(":", 1)[0]
    if module.endswith(".plugin"):
        module = module[: -len(".plugin")] + ".schemas"
    try:
        mod = importlib.import_module(module)
    except Exception:  # noqa: BLE001
        return None
    return getattr(mod, schema_name, None)


def _unsupported_schema_fields(schema: dict) -> list[str]:
    """只允许 string/number/integer/boolean/enum 与 primitive 数组（契约 §6.4）。"""
    bad: list[str] = []
    defs = schema.get("$defs", {})
    for name, prop in (schema.get("properties") or {}).items():
        if not isinstance(prop, dict):
            bad.append(f"{name}:非对象定义")
            continue
        if "$ref" in prop:
            target = defs.get(str(prop["$ref"]).split("/")[-1], {})
            if target.get("type") == "object" or "properties" in target:
                bad.append(f"{name}:嵌套对象")
            continue
        kind = prop.get("type")
        if kind == "object" or "properties" in prop:
            bad.append(f"{name}:嵌套对象")
        elif kind == "array":
            items = prop.get("items") or {}
            item_kind = items.get("type")
            if item_kind == "object" or "properties" in items:
                bad.append(f"{name}:对象数组")
            elif item_kind not in (SCHEMA_ALLOWED_TYPES - {"array"}):
                bad.append(f"{name}:数组元素类型 {item_kind}")
        elif kind not in SCHEMA_ALLOWED_TYPES:
            bad.append(f"{name}:{kind}")
    return bad


@app.get("/api/v1/plugins/{plugin_id}/schemas/{schema_name}")
def plugin_schema(plugin_id: str, schema_name: str) -> dict:
    """契约 §6.4：导出 Pydantic JSON Schema，仅支持受控子集。"""
    try:
        loaded = registry.get(plugin_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    model = _resolve_schema(loaded.manifest, schema_name)
    if model is None or not hasattr(model, "model_json_schema"):
        raise HTTPException(404, f"未找到 Schema：{schema_name}")
    schema = model.model_json_schema()
    bad = _unsupported_schema_fields(schema)
    if bad:
        raise HTTPException(422, f"Schema 含不受支持的字段：{bad}")
    return {"plugin_id": plugin_id, "schema_name": schema_name, "schema": schema}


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

    declared_actions = _declared_actions(loaded.manifest)
    declared: list[str] = [item["id"] for item in declared_actions]
    if action_id not in declared:
        raise HTTPException(400, f"插件 {plugin_id} 未声明 action：{action_id}；已声明 {declared}")
    kind = next((item.get("action_kind") for item in declared_actions if item["id"] == action_id), None)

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
        elif kind in {"approve_gate", "reject_gate"}:
            run = _require_run(payload.project_id, payload.run_id)
            stage = str(payload.parameters.get("stage") or run.current_stage or "")
            if not stage:
                raise HTTPException(409, "无法确定要处理的门禁阶段")
            decision = "approve" if kind == "approve_gate" else "reject"
            orchestrator.approve(run.id, stage, decision, payload.note)
            detail = {"run_id": run.id, "detail": f"{stage} 门禁已{('批准' if decision == 'approve' else '驳回')}"}
        elif kind == "start_stage":
            run = _latest_run(payload.project_id)
            if run and run.status not in {"COMPLETED", "CANCELLED", "FAILED_TERMINAL"}:
                raise HTTPException(409, f"项目已有进行中的运行：{run.status}")
            run_id = orchestrator.start(payload.project_id)
            detail = {"run_id": run_id, "detail": "已按插件声明的 action_kind=start_stage 启动流程"}
        elif kind in {"rerun_experiment", "export"}:
            raise HTTPException(501, ACTION_KINDS[str(kind)]["reason"])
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
    return {
        "ok": True,
        "plugins": len(registry.plugins),
        "llm_mode": models.mode,
        "maf_version": MAF_VERSION,
        "maf_agents": len(maf_workflow.roster()),
    }
