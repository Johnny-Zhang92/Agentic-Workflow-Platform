"""ARP-Lite V0.1 统一模块契约（唯一事实来源）。

四个学生团队只能通过本文件定义的类型与平台交互。任何字段变更都属于
公共接口变更，必须走变更申请并同步 Contract Tests。
"""

from __future__ import annotations

import re
import uuid
from enum import Enum
from pathlib import PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

CONTRACT_VERSION = "0.1"
MODULE_IDS: tuple[str, ...] = ("IDEA", "RESEARCH", "WRITING", "REVIEW")
Severity = Literal["info", "warning", "major", "critical"]
Priority = Literal["low", "medium", "high"]


def new_id(prefix: str) -> str:
    """生成带前缀的唯一 ID，例如 art_3f2a1b9c。"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _check_module_id(value: str) -> str:
    if value not in MODULE_IDS:
        raise ValueError(f"module_id 必须是 {MODULE_IDS} 之一，收到 {value!r}")
    return value


class ModuleStatus(str, Enum):
    COMPLETED = "completed"
    NEEDS_REVISION = "needs_revision"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ReviewDecision(str, Enum):
    ACCEPT = "accept"
    MINOR_REVISION = "minor_revision"
    MAJOR_REVISION = "major_revision"
    REJECT = "reject"


class ArtifactRef(BaseModel):
    """跨模块传递的科研文件引用。模块之间不传绝对路径。"""

    artifact_id: str
    project_id: str
    artifact_type: str
    filename: str

    version: int = Field(default=1, ge=1)
    relative_path: str
    sha256: str = Field(min_length=64, max_length=64)
    media_type: str = "text/markdown"

    created_by_module: str
    created_by_run: str | None = None
    parent_artifact_id: str | None = None

    @field_validator("created_by_module")
    @classmethod
    def _validate_module(cls, v: str) -> str:
        return _check_module_id(v)

    @field_validator("relative_path")
    @classmethod
    def _validate_relative_path(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("relative_path 不能为空")
        normalized = v.replace("\\", "/")
        if re.match(r"^[A-Za-z]:", normalized):
            raise ValueError("relative_path 不允许使用盘符绝对路径")
        path = PurePosixPath(normalized)
        if path.is_absolute():
            raise ValueError("relative_path 不允许使用绝对路径")
        if any(part in ("..", "") for part in path.parts):
            raise ValueError("relative_path 不允许路径穿越")
        return normalized


class ModuleManifest(BaseModel):
    module_id: str
    name: str
    version: str
    description: str

    contract_version: str = CONTRACT_VERSION
    capabilities: list[str] = Field(default_factory=list)

    default_timeout_seconds: int = Field(default=900, ge=1, le=86_400)
    enabled: bool = True

    @field_validator("module_id")
    @classmethod
    def _validate_module(cls, v: str) -> str:
        return _check_module_id(v)


class ModuleRequest(BaseModel):
    contract_version: str = CONTRACT_VERSION

    request_id: str = Field(default_factory=lambda: new_id("req"))
    project_id: str
    run_id: str = Field(default_factory=lambda: new_id("run"))

    module_id: str
    task_description: str

    input_artifacts: list[ArtifactRef] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)

    timeout_seconds: int = Field(default=900, ge=1, le=86_400)
    revision_round: int = Field(default=0, ge=0)
    parent_run_id: str | None = None

    @field_validator("module_id")
    @classmethod
    def _validate_module(cls, v: str) -> str:
        return _check_module_id(v)

    @model_validator(mode="after")
    def _check_contract(self) -> ModuleRequest:
        if self.contract_version != CONTRACT_VERSION:
            raise ValueError(
                f"contract_version 不匹配：平台为 {CONTRACT_VERSION}，请求为 {self.contract_version}"
            )
        return self


class Finding(BaseModel):
    finding_id: str = Field(default_factory=lambda: new_id("find"))
    category: str
    severity: Severity = "info"
    description: str

    evidence_artifact_ids: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    requires_action: bool = False


class RevisionTask(BaseModel):
    task_id: str = Field(default_factory=lambda: new_id("rev"))

    target_module: str
    issue_category: str
    priority: Priority = "medium"

    description: str
    required_action: str
    acceptance_criteria: list[str] = Field(min_length=1)

    source_run_id: str
    source_artifact_ids: list[str] = Field(default_factory=list)

    max_attempts: int = Field(default=2, ge=1, le=10)

    @field_validator("target_module")
    @classmethod
    def _validate_target(cls, v: str) -> str:
        return _check_module_id(v)


class ModuleResult(BaseModel):
    contract_version: str = CONTRACT_VERSION

    request_id: str
    project_id: str
    run_id: str
    module_id: str

    status: ModuleStatus

    output_artifacts: list[ArtifactRef] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    revision_tasks: list[RevisionTask] = Field(default_factory=list)

    review_decision: ReviewDecision | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""

    error_code: str | None = None
    error_message: str | None = None

    @field_validator("module_id")
    @classmethod
    def _validate_module(cls, v: str) -> str:
        return _check_module_id(v)

    @model_validator(mode="after")
    def _check_consistency(self) -> ModuleResult:
        if self.status is ModuleStatus.NEEDS_REVISION and not self.revision_tasks:
            raise ValueError("status=needs_revision 时必须提供至少一个 RevisionTask")
        if self.status is ModuleStatus.FAILED and not (self.error_code or self.error_message):
            raise ValueError("status=failed 时必须提供 error_code 或 error_message")
        if self.status is ModuleStatus.COMPLETED and self.error_message:
            raise ValueError("status=completed 时不允许携带 error_message")
        return self


class ExperimentResult(BaseModel):
    experiment_id: str = Field(default_factory=lambda: new_id("exp"))
    benchmark_id: str
    algorithm_id: str

    config: dict[str, Any]
    seeds: list[int]

    status: Literal["completed", "failed", "timeout"] = "completed"
    output_artifacts: list[ArtifactRef] = Field(default_factory=list)

    metrics: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""
    error_message: str | None = None


class ProjectStatus(str, Enum):
    CREATED = "CREATED"
    IDEA_RUNNING = "IDEA_RUNNING"
    WAITING_IDEA_APPROVAL = "WAITING_IDEA_APPROVAL"
    RESEARCH_RUNNING = "RESEARCH_RUNNING"
    WAITING_RESEARCH_APPROVAL = "WAITING_RESEARCH_APPROVAL"
    WRITING_RUNNING = "WRITING_RUNNING"
    REVIEW_RUNNING = "REVIEW_RUNNING"
    REVISION_PENDING = "REVISION_PENDING"
    HUMAN_DECISION = "HUMAN_DECISION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
