"""ARP-Lite 正式契约（与 docs/contracts/contract-freeze-v0.1.md 一一对应）。

平台、插件、Runner 三方共同依赖本文件；任何变更都必须同步契约文档并升版本号。
"""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

CONTRACT_VERSION = "0.2"
PLUGIN_API_VERSION = "0.2"
SUPPORTED_PLUGIN_API_VERSIONS: tuple[str, ...] = ("0.2", "0.1")   # 0.1 为过渡期兼容，加载时告警

STAGES: tuple[str, ...] = ("IDEA", "RESEARCH", "WRITING", "REVIEW")
PLUGIN_IDS: tuple[str, ...] = ("arp.idea", "arp.research", "arp.writing", "arp.review")
STAGE_TO_PLUGIN: dict[str, str] = {
    "IDEA": "arp.idea",
    "RESEARCH": "arp.research",
    "WRITING": "arp.writing",
    "REVIEW": "arp.review",
}
PLUGIN_TO_STAGE: dict[str, str] = {v: k for k, v in STAGE_TO_PLUGIN.items()}

ARTIFACT_TYPES: tuple[str, ...] = (
    # IDEA
    "idea_audit_report", "research_proposal", "related_work_report",
    "idea_parsing_report", "search_strategy", "paper_reading_notes",
    "related_work_matrix", "claim_verification", "novelty_assessment",
    "research_gap", "journal_fit_report", "agent_discussion",
    # RESEARCH
    "method_specification", "algorithm_pseudocode", "experiment_protocol",
    "source_code", "experiment_run", "experiment_results", "raw_data", "figure",
    "research_task_graph", "problem_formulation", "experiment_design",
    "baseline_results", "sensitivity_analysis", "statistical_analysis",
    "optimization_proposals", "reproducibility_notes",
    # WRITING
    "manuscript", "claim_evidence_map", "references", "material_inventory",
    "paper_outline", "citation_verification", "consistency_report",
    # REVIEW
    "review_report", "review_decision", "revision_report",
    "consolidated_review", "re_review_report",
)

CAPABILITIES: tuple[str, ...] = (
    "literature_search",
    "paper_reading",
    "novelty_assessment",
    "journal_fit",
    "proposal_refinement",
    "research_planning",
    "method_design",
    "experiment_design",
    "experiment_execution",
    "result_analysis",
    "outline",
    "drafting",
    "figure_generation",
    "citation_check",
    "consistency_check",
    "peer_review",
    "decision",
    "revision_routing",
)

PERMISSIONS: tuple[str, ...] = (
    "model.invoke",
    "literature.search",
    "artifact.read",
    "artifact.write",
    "experiment.execute",
    "event.publish",
    "project.read",
)

RENDERERS: tuple[str, ...] = (
    "markdown",
    "structured_document",
    "table",
    "chart_and_table",
    "code",
    "json",
    "image",
)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


# --------------------------------------------------------------------------- 枚举
class Stage(str, Enum):
    IDEA = "IDEA"
    RESEARCH = "RESEARCH"
    WRITING = "WRITING"
    REVIEW = "REVIEW"


class PluginStatus(str, Enum):
    COMPLETED = "COMPLETED"
    NEEDS_USER_INPUT = "NEEDS_USER_INPUT"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class RunStatus(str, Enum):
    CREATED = "CREATED"
    IDEA_RUNNING = "IDEA_RUNNING"
    WAITING_IDEA_APPROVAL = "WAITING_IDEA_APPROVAL"
    RESEARCH_RUNNING = "RESEARCH_RUNNING"
    WAITING_EXPERIMENT_APPROVAL = "WAITING_EXPERIMENT_APPROVAL"
    EXPERIMENT_RUNNING = "EXPERIMENT_RUNNING"
    WAITING_RESEARCH_APPROVAL = "WAITING_RESEARCH_APPROVAL"
    WRITING_RUNNING = "WRITING_RUNNING"
    REVIEW_RUNNING = "REVIEW_RUNNING"
    REVISION_REQUIRED = "REVISION_REQUIRED"
    REVISION_RUNNING = "REVISION_RUNNING"
    FINAL_APPROVAL = "FINAL_APPROVAL"
    COMPLETED = "COMPLETED"
    PAUSED = "PAUSED"
    CANCELLED = "CANCELLED"
    FAILED_RETRYABLE = "FAILED_RETRYABLE"
    FAILED_TERMINAL = "FAILED_TERMINAL"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
    REJECTED_TERMINAL = "REJECTED_TERMINAL"


class ArtifactStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"
    ARCHIVED = "ARCHIVED"


class RevisionStatus(str, Enum):
    OPEN = "OPEN"
    ASSIGNED = "ASSIGNED"
    RUNNING = "RUNNING"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


Severity = Literal["info", "warning", "major", "critical"]


# --------------------------------------------------------------------------- 数据对象
class ArtifactRef(BaseModel):
    artifact_id: str
    project_id: str
    artifact_type: str
    version: int = Field(ge=1)
    uri: str
    relative_path: str
    sha256: str = Field(min_length=64, max_length=64)
    media_type: str = "text/plain"
    size_bytes: int = Field(ge=0)
    created_by_plugin: str
    created_by_version: str
    parent_artifact_ids: list[str] = Field(default_factory=list)
    status: ArtifactStatus = ArtifactStatus.DRAFT
    created_at: str = ""

    @field_validator("created_by_plugin")
    @classmethod
    def _plugin(cls, value: str) -> str:
        if not value.startswith("arp."):
            raise ValueError(f"created_by_plugin 必须是 plugin_id：{value!r}")
        return value

    @field_validator("relative_path")
    @classmethod
    def _safe_path(cls, value: str) -> str:
        normalized = value.replace("\\", "/")
        if normalized.startswith("/") or ".." in normalized.split("/"):
            raise ValueError("relative_path 必须是 Artifact Store 内的安全相对路径")
        return normalized

    @field_validator("uri")
    @classmethod
    def _uri(cls, value: str) -> str:
        if not value.startswith("artifact://"):
            raise ValueError("uri 必须是 artifact:// 开头的逻辑标识")
        return value


class Finding(BaseModel):
    finding_id: str = Field(default_factory=lambda: new_id("find"))
    category: str
    severity: Severity = "info"
    description: str
    evidence_artifact_ids: list[str] = Field(default_factory=list)
    location: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    requires_action: bool = False


class RevisionTask(BaseModel):
    revision_id: str = Field(default_factory=lambda: new_id("rev"))
    project_id: str
    source_run_id: str
    source_review_id: str | None = None
    target_plugin_id: str
    issue_category: str
    severity: Literal["minor", "major", "critical"]
    description: str
    evidence_refs: list[str] = Field(default_factory=list)
    required_actions: list[str] = Field(min_length=1)
    acceptance_criteria: list[str] = Field(min_length=1)
    resume_from_stage: Literal["IDEA", "RESEARCH", "WRITING"] = "WRITING"
    invalidates: list[str] = Field(default_factory=list)
    max_attempts: int = Field(default=2, ge=1, le=5)
    status: RevisionStatus = RevisionStatus.OPEN

    @field_validator("target_plugin_id")
    @classmethod
    def _target(cls, value: str) -> str:
        if value not in PLUGIN_IDS:
            raise ValueError(f"target_plugin_id 必须是 {PLUGIN_IDS} 之一，收到 {value!r}")
        return value


class PluginManifest(BaseModel):
    plugin_id: str
    display_name: str
    version: str
    plugin_api_version: str = PLUGIN_API_VERSION
    description: str
    entrypoint: str
    capabilities: list[str] = Field(min_length=1)
    permissions: list[str] = Field(default_factory=list)
    input_schema: str = ""
    output_schema: str = ""
    ui_contributions: dict[str, Any] = Field(default_factory=dict)
    timeouts: dict[str, Any] = Field(default_factory=dict)
    model_profiles: list[str] = Field(default_factory=lambda: ["default"])

    @field_validator("plugin_id")
    @classmethod
    def _plugin_id(cls, value: str) -> str:
        if value not in PLUGIN_IDS:
            raise ValueError(f"未登记的 plugin_id：{value!r}")
        return value

    @field_validator("plugin_api_version")
    @classmethod
    def _api_version(cls, value: str) -> str:
        if value not in SUPPORTED_PLUGIN_API_VERSIONS:
            raise ValueError(
                f"plugin_api_version 必须是 {SUPPORTED_PLUGIN_API_VERSIONS} 之一，收到 {value!r}"
            )
        return value

    @field_validator("capabilities")
    @classmethod
    def _capabilities(cls, values: list[str]) -> list[str]:
        unknown = [v for v in values if v not in CAPABILITIES]
        if unknown:
            raise ValueError(f"capabilities 含未登记能力：{unknown}")
        return values

    @field_validator("permissions")
    @classmethod
    def _permissions(cls, values: list[str]) -> list[str]:
        unknown = [v for v in values if v not in PERMISSIONS]
        if unknown:
            raise ValueError(f"permissions 含未登记权限：{unknown}")
        return values

    @field_validator("entrypoint")
    @classmethod
    def _entrypoint(cls, value: str) -> str:
        if ":" not in value:
            raise ValueError("entrypoint 必须是 module.path:ClassName")
        return value


class PluginRequest(BaseModel):
    contract_version: str = CONTRACT_VERSION
    request_id: str = Field(default_factory=lambda: new_id("req"))
    project_id: str
    run_id: str
    stage: Stage
    plugin_id: str
    action_id: str = Field(default_factory=lambda: new_id("act"))
    task_description: str = ""
    input_artifacts: list[ArtifactRef] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    revision_tasks: list[RevisionTask] = Field(default_factory=list)
    timeout_seconds: int = 900


class PluginResult(BaseModel):
    contract_version: str = CONTRACT_VERSION
    request_id: str
    project_id: str
    run_id: str
    action_id: str
    plugin_id: str
    status: PluginStatus
    summary: str = ""
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    revision_tasks: list[RevisionTask] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    next_action: str | None = None
    error_code: str | None = None
    error_message: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> PluginResult:
        if self.status is PluginStatus.NEEDS_USER_INPUT and not self.next_action:
            raise ValueError("status=NEEDS_USER_INPUT 时 next_action 必须非空")
        if self.status is PluginStatus.FAILED and not (self.error_code or self.error_message):
            raise ValueError("status=FAILED 时 error_code 或 error_message 必须非空")
        if self.status is PluginStatus.COMPLETED and self.error_message:
            raise ValueError("status=COMPLETED 时不允许携带 error_message")
        return self


class ValidationResult(BaseModel):
    ok: bool = True
    errors: list[str] = Field(default_factory=list)


class HealthStatus(BaseModel):
    healthy: bool = True
    detail: str = ""


class CheckpointRef(BaseModel):
    checkpoint_id: str
    project_id: str
    run_id: str
    stage: Stage
    plugin_id: str
    plugin_version: str
    checkpoint_type: str
    created_at: str


# --------------------------------------------------------------------------- Runner
class ExperimentSpec(BaseModel):
    experiment_id: str = ""
    project_id: str
    run_id: str
    action_id: str
    plugin_id: str = "arp.research"
    benchmark_id: str
    image: str = "arp-lite/benchmark:0.1"
    entrypoint: list[str] = Field(default_factory=lambda: ["python", "run_benchmark.py"])
    params: dict[str, Any] = Field(default_factory=dict)
    seeds: list[int] = Field(default_factory=lambda: [0, 1, 2])
    base_seed: int = 20261209
    num_seeds: int = 0          # >0 时 Runner 用 SeedSequence 从 base_seed 展开，忽略 seeds
    timeout_seconds: int = 600
    cpu_limit: float = 1.0
    memory_limit_mb: int = 2048
    disk_limit_mb: int = 512
    network: bool = False       # V0.2 由 Runner 强制 False
    input_artifact_ids: list[str] = Field(default_factory=list)


class ExperimentResult(BaseModel):
    experiment_id: str
    status: Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "TIMEOUT"]
    exit_code: int | None = None
    duration_ms: int | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    error_message: str | None = None
    idempotent_replay: bool = False


# --------------------------------------------------------------------------- 事件
EVENT_TYPES: tuple[str, ...] = (
    "run.started",
    "run.paused",
    "run.resumed",
    "run.completed",
    "run.failed",
    "stage.started",
    "stage.completed",
    "stage.failed",
    "agent.started",
    "agent.status",
    "tool.started",
    "tool.completed",
    "artifact.created",
    "approval.required",
    "approval.resolved",
    "review.decision",
    "revision.created",
    "revision.resolved",
    "plugin.invalid",
    "checkpoint.saved",
    "plugin.action",
    "plugin.reloaded",
)


def build_event(
    event_type: str,
    *,
    project_id: str,
    run_id: str,
    stage: str | None = None,
    plugin_id: str | None = None,
    agent_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"未登记事件类型：{event_type}")
    return {
        "event_id": new_id("evt"),
        "timestamp": "",
        "project_id": project_id,
        "run_id": run_id,
        "stage": stage,
        "plugin_id": plugin_id,
        "agent_id": agent_id,
        "event_type": event_type,
        "payload": payload or {},
    }
