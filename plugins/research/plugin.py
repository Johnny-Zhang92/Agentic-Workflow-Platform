"""RESEARCH Plugin：规划 → 方法/伪代码 → 真实实验 → 结果分析。"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from core.contracts import (
    ExperimentSpec,
    Finding,
    HealthStatus,
    PluginManifest,
    PluginRequest,
    PluginResult,
    ValidationResult,
)
from plugins._shared import completed, parse_json, run_agents, text_of

SYSTEM_PLANNER = """你是实验设计 Agent。把研究问题转成可复现的实验方案：
两阶段 MDP、K 个 B 动作、mu=-0.1、sigma、episodes、runs、种子；对比 Q-learning 与 Double Q-learning。"""


class ResearchPlugin:
    plugin_id = "arp.research"
    version = "1.0.0"

    def manifest(self) -> PluginManifest:
        path = Path(__file__).with_name("manifest.yaml")
        return PluginManifest(**yaml.safe_load(path.read_text(encoding="utf-8")))

    async def initialize(self, context) -> None:  # noqa: ARG002
        return None

    async def validate_input(self, request: PluginRequest) -> ValidationResult:
        if "experiment.execute" not in request.parameters.get("_permissions", ["experiment.execute"]):
            return ValidationResult()
        return ValidationResult()

    async def health_check(self) -> HealthStatus:
        return HealthStatus(healthy=True, detail="research plugin ready")

    async def resume(self, checkpoint, context) -> PluginResult:  # noqa: ARG002
        raise NotImplementedError

    async def cancel(self, action_id: str) -> None:  # noqa: ARG002
        return None

    async def run(self, request: PluginRequest, context) -> PluginResult:
        material = text_of(context, [ref.artifact_id for ref in request.input_artifacts])
        revision_tasks = request.revision_tasks

        def planner() -> dict:
            raw = context.llm(
                f"已确认的研究方案：\n{material}\n\n"
                "请输出 JSON：{hypothesis, K, sigma, episodes, runs, seeds, metrics}",
                system=SYSTEM_PLANNER,
                json_mode=True,
            )
            return parse_json(raw)

        def method_writer() -> str:
            return context.llm(
                f"研究方案：{material}\n请写 Method 小节（含两阶段 MDP 定义与 Q 值更新公式）。",
                system="你是方法设计 Agent，不得编造实验数值。",
            )

        plan_json = run_agents({"planner": planner, "method": method_writer})
        raw_plan = plan_json.get("planner") or {}
        plan = raw_plan.get("plan") if isinstance(raw_plan.get("plan"), dict) else raw_plan
        seeds = plan.get("seeds") if isinstance(plan.get("seeds"), list) else [0]
        params = {
            "K": _as_int(plan.get("K"), 10),
            "sigma": _as_float(plan.get("sigma"), 1.0),
            "episodes": _as_int(plan.get("episodes"), 300),
            "runs": _as_int(plan.get("runs"), 1000),
            "seed": _as_int(seeds[0] if seeds else 0, 0),
        }
        # 返工时按审稿要求增加证据量
        if revision_tasks:
            params["runs"] = max(params["runs"], 2000)
            params["sigma"] = params["sigma"] or 1.0

        protocol = {
            "benchmark_id": "q_learning_maximization_bias",
            "params": params,
            "algorithms": ["q_learning", "double_q_learning"],
            "metrics": ["optimal_action_rate", "mean_bias", "theory_bias"],
            "revision_tasks": [task.issue_category for task in revision_tasks],
        }
        protocol_ref = context.put_text(
            "experiment_protocol",
            "experiment_protocol.yaml",
            yaml.safe_dump(protocol, allow_unicode=True, sort_keys=False),
            media_type="application/yaml",
        )

        context.emit("tool.started", {"tool": "experiment_runner", "params": params}, agent_id="executor")
        result = context.run_experiment(
            ExperimentSpec(
                project_id=request.project_id,
                run_id=request.run_id,
                action_id=request.action_id,
                benchmark_id="q_learning_maximization_bias",
                params=params,
                seeds=[params["seed"]],
            )
        )
        context.emit(
            "tool.completed",
            {"tool": "experiment_runner", "status": result.status, "metrics": result.metrics},
            agent_id="executor",
        )
        if result.status != "SUCCEEDED":
            return completed(
                request,
                self.plugin_id,
                summary=f"实验失败：{result.error_message}",
                artifacts=[protocol_ref],
                metrics={"experiment_status": result.status},
                status=self._failed_status(),
            )

        artifact_refs = []
        produced = []
        for item in result.artifacts:
            path = Path(item.get("path", ""))
            if not path.exists():
                continue
            content = path.read_text(encoding="utf-8", errors="replace")
            ref = context.put_text(
                item.get("artifact_type", "raw_data"),
                item.get("filename", path.name),
                content,
                media_type=item.get("media_type"),
            )
            artifact_refs.append(ref)
            if item.get("artifact_type") == "experiment_results":
                produced.append(content)

        results_text = produced[0] if produced else json.dumps(result.metrics, ensure_ascii=False)
        analysis = parse_json(
            context.llm(
                f"真实实验指标：{json.dumps(result.metrics, ensure_ascii=False)}\n"
                f"结果表：{results_text[:2000]}\n"
                "请输出 JSON：{supports_hypothesis, interpretation, caveats, next_steps, optimization_proposals}",
                system="你是结果分析 Agent。只依据给定数据，不得编造。",
                json_mode=True,
            )
        )

        method_md = f"""# Method

## Problem Formulation
两阶段 MDP：状态 A 选择 Left 进入 B（奖励 0），选择 Right 终止（奖励 0）；
状态 B 有 K={params['K']} 个动作，奖励 R ~ N(mu=-0.1, sigma^2={params['sigma']}^2)。

## Q-learning 更新
`Q(A,Left) ← Q(A,Left) + α[0 + γ·max_a Q(B,a) − Q(A,Left)]`
`Q(B,a) ← Q(B,a) + α[R − Q(B,a)]`

## Double Q-learning 更新
维护 Q1、Q2；每步随机更新其中一张表；动作选择使用 (Q1+Q2)/2。

{plan_json.get('method', '')}
"""
        method_ref = context.put_text("method_specification", "method.md", method_md)

        pseudocode = """# Algorithm Pseudocode

```text
for run in 1..runs:
    init Q_A[2], Q_B[K]
    for episode in 1..episodes:
        a = eps_greedy(Q_A)
        if a == Right: update(Q_A[Right], 0); continue
        arm = eps_greedy(Q_B); r = N(mu, sigma)
        update(Q_B[arm], r)
        update(Q_A[Left], 0 + gamma * max(Q_B))
```
"""
        pseudo_ref = context.put_text("algorithm_pseudocode", "pseudocode.md", pseudocode)

        supports = bool(analysis.get("supports_hypothesis"))
        findings = [
            Finding(
                category="experiment_support",
                severity="info" if supports else "major",
                description=str(analysis.get("interpretation") or "结果分析完成")[:500],
                evidence_artifact_ids=[ref.artifact_id for ref in artifact_refs[:2]] + [method_ref.artifact_id],
                confidence=0.7,
                requires_action=not supports,
            )
        ]
        return completed(
            request,
            self.plugin_id,
            summary=f"RESEARCH 完成：实验 {result.status}，指标 {result.metrics}",
            artifacts=[protocol_ref, method_ref, pseudo_ref, *artifact_refs],
            findings=findings,
            metrics={
                "experiment_status": result.status,
                "params": params,
                **result.metrics,
                "supports_hypothesis": supports,
            },
        )

    @staticmethod
    def _failed_status():
        from core.contracts import PluginStatus

        return PluginStatus.FAILED

def _first_scalar(value):
    if isinstance(value, dict):
        for key in ("value", "default", "K", "n"):
            if key in value:
                return _first_scalar(value[key])
        for item in value.values():
            scalar = _first_scalar(item)
            if scalar is not None:
                return scalar
        return None
    if isinstance(value, (list, tuple)):
        return _first_scalar(value[0]) if value else None
    return value


def _as_int(value, default: int) -> int:
    scalar = _first_scalar(value)
    try:
        return int(float(scalar))
    except (TypeError, ValueError):
        return default


def _as_float(value, default: float) -> float:
    scalar = _first_scalar(value)
    try:
        return float(scalar)
    except (TypeError, ValueError):
        return default