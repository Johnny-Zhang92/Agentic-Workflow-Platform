"""RESEARCH 模块：实验规划 → 多噪声档真实 Benchmark → 结果分析。

关键约束：所有实验数字必须来自 Execution 层的真实返回，不允许模型生成。
本轮实现固定做「噪声档 × 算法」的小型扫描，用同一批种子对比候选与基线，
从而能检验“噪声越大、Double Q 的偏差抑制越明显”这类可证伪假设。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from arp_lite.core.context import ModuleContext
from arp_lite.core.contracts import (
    ArtifactRef,
    Finding,
    ModuleManifest,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
)
from modules._common import agent_json, agent_text, format_inputs, read_inputs

BENCHMARK = "q_learning_maximization_bias"
ALLOWED_ALGORITHMS = {"q_learning", "double_q_learning"}
DEFAULT_NOISE_LEVELS = [0.5, 2.0]

SYSTEM_PLANNER = """你是实验设计 Agent。把研究想法转成可在固定 Benchmark 上执行的实验方案。
可用 Benchmark 只有一个：q_learning_maximization_bias（Gaussian bandit，真实 Q 值已知，
可精确计算过估计偏差与 Q 值 RMSE）。可用算法：q_learning、double_q_learning。
参数范围：num_actions 2-16，reward_noise_std 0-2，num_steps 500-8000，alpha 0.01-0.5，epsilon 0-0.3。"""

SYSTEM_ANALYST = """你是实验分析 Agent。只依据给定的真实指标做判断，不得编造数字或补充未运行的实验。
若证据不足以支持假设，必须明确说明不支持的方面。"""


class ResearchModule:
    @property
    def manifest(self) -> ModuleManifest:
        return ModuleManifest(
            module_id="RESEARCH",
            name="Research Execution",
            version="0.3.0",
            description="研究方案设计与多噪声档真实 Benchmark 实验执行",
            capabilities=["research_planning", "method_design", "experiment_execution"],
            default_timeout_seconds=1200,
        )

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult:
        inputs = await read_inputs(context, request.input_artifacts, limit=3500)
        material = format_inputs(inputs, total_limit=6000)
        revision_tasks = request.parameters.get("revision_tasks") or []
        tasks_text = json.dumps(revision_tasks, ensure_ascii=False)[:2500] if revision_tasks else "无"

        plan = await agent_json(
            context,
            agent_id="experiment_planner",
            system=SYSTEM_PLANNER,
            user=(
                f"上游材料：\n{material}\n\n"
                f"上一轮审稿要求（本轮必须体现到实验设计）：{tasks_text}\n\n"
                "请输出 JSON：{\"hypothesis\":str,\"benchmark_id\":str,\"algorithm_id\":str,"
                "\"baseline_algorithm_id\":str,\"config\":{\"num_actions\":int,"
                "\"reward_noise_std\":float,\"num_steps\":int,\"alpha\":float,\"epsilon\":float},"
                "\"noise_levels\":[float,float],\"seeds\":[int],\"metrics\":[str],\"rationale\":str}"
            ),
            required=["hypothesis", "benchmark_id", "algorithm_id", "config", "seeds"],
        )
        plan = self._sanitize_plan(plan, context, revision_round=request.revision_round)

        base_config = {
            "num_actions": int(plan["config"].get("num_actions", 8)),
            "num_steps": int(plan["config"].get("num_steps", 3000)),
            "alpha": float(plan["config"].get("alpha", 0.1)),
            "epsilon": float(plan["config"].get("epsilon", 0.1)),
        }
        seeds: list[int] = plan["seeds"] or [0, 1, 2]
        noise_levels: list[float] = plan["noise_levels"]

        runs: list[dict[str, Any]] = []
        bench_refs: list[ArtifactRef] = []
        for algorithm in (plan["algorithm_id"], plan["baseline_algorithm_id"]):
            for noise in noise_levels:
                cfg = {**base_config, "reward_noise_std": noise}
                result = await self._run(context, request, algorithm, cfg, seeds)
                runs.append(
                    {
                        "algorithm": algorithm,
                        "noise": noise,
                        "aggregate": result["metrics"].get("aggregate", {}),
                        "per_seed": result["metrics"].get("per_seed", []),
                        "artifacts": [ref["artifact_id"] for ref in result.get("output_artifacts", [])],
                    }
                )
                bench_refs.extend(ArtifactRef(**ref) for ref in result.get("output_artifacts", []))

        delta_table = self._delta_table(runs, plan["algorithm_id"], plan["baseline_algorithm_id"])
        analysis = await agent_json(
            context,
            agent_id="result_analyst",
            system=SYSTEM_ANALYST,
            user=(
                f"假设：{plan['hypothesis']}\n"
                f"真实指标（按噪声档）：{json.dumps(runs, ensure_ascii=False)[:4000]}\n"
                f"候选-基线差值：{json.dumps(delta_table, ensure_ascii=False)}\n"
                f"上一轮审稿要求：{tasks_text}\n\n"
                "请输出 JSON：{\"supports_hypothesis\":true|false,\"key_numbers\":{str:number},"
                "\"interpretation\":str,\"caveats\":[str],\"next_steps\":[str],"
                "\"revision_response\":[{\"issue\":str,\"how_addressed\":str}],\"confidence\":0-1}"
            ),
            required=["supports_hypothesis", "interpretation"],
        )

        method_md = await agent_text(
            context,
            agent_id="method_writer",
            system="你是方法描述 Agent。写清楚算法、环境、参数、指标定义与可复现信息，不要编造结果。",
            user=(
                f"实验方案：{json.dumps(plan, ensure_ascii=False)}\n"
                f"实际执行：基础配置 {json.dumps(base_config)}，噪声档 {noise_levels}，种子 {seeds}\n"
                "请写 700 字以内的 Method 小节（Markdown），包含偏差与 RMSE 的定义。"
            ),
        )

        spec_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="EXPERIMENT_CONFIG",
            filename="experiment_spec.json",
            content=json.dumps(
                {
                    "plan": plan,
                    "executed": {
                        "base_config": base_config,
                        "noise_levels": noise_levels,
                        "seeds": seeds,
                        "algorithms": [plan["algorithm_id"], plan["baseline_algorithm_id"]],
                    },
                    "runs": runs,
                },
                ensure_ascii=False,
                indent=2,
            ),
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )
        method_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="METHOD",
            filename="method.md",
            content=method_md,
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )

        code_path = (
            Path(__file__).resolve().parents[2]
            / "src"
            / "arp_lite"
            / "benchmarks"
            / "q_learning"
            / "algorithms.py"
        )
        code_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="SOURCE_CODE",
            filename="algorithms.py",
            content=code_path.read_text(encoding="utf-8"),
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )

        manifest_lines = [
            "## Artifact 清单",
            "| Artifact | 类型 | 用途 |",
            "|---|---|---|",
            "| （本文件） | RESEARCH_PACKAGE | 研究包汇总 |",
            f"| {method_ref.artifact_id} | METHOD | 方法描述 |",
            f"| {code_ref.artifact_id} | SOURCE_CODE | 算法实现（可直接复算） |",
            f"| {spec_ref.artifact_id} | EXPERIMENT_CONFIG | 实验配置与逐次运行记录 |",
        ]
        for ref in bench_refs:
            manifest_lines.append(
                f"| {ref.artifact_id} | {ref.artifact_type} | {ref.filename}（真实执行输出） |"
            )
        manifest_md = "\n".join(manifest_lines)

        package = self._package_markdown(
            plan,
            base_config,
            noise_levels,
            seeds,
            runs,
            delta_table,
            analysis,
            inputs,
            revision_tasks,
            manifest_md,
        )
        package_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="RESEARCH_PACKAGE",
            filename="research_package.md",
            content=package,
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )

        support = bool(analysis.get("supports_hypothesis"))
        findings = [
            Finding(
                category="experiment_support",
                severity="info" if support else "major",
                description=(
                    f"假设{'得到' if support else '未得到'}支持：{analysis.get('interpretation', '')}"
                )[:500],
                evidence_artifact_ids=[package_ref.artifact_id]
                + [ref.artifact_id for ref in bench_refs[:2]],
                confidence=_confidence(analysis),
                requires_action=not support,
            )
        ]
        for caveat in analysis.get("caveats", [])[:3]:
            findings.append(
                Finding(
                    category="experiment_support",
                    severity="warning",
                    description=str(caveat)[:300],
                    evidence_artifact_ids=[package_ref.artifact_id],
                    requires_action=False,
                )
            )

        return ModuleResult(
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=self.manifest.module_id,
            status=ModuleStatus.COMPLETED,
            output_artifacts=[package_ref, method_ref, spec_ref, code_ref, *bench_refs],
            findings=findings,
            metrics={
                "algorithm": plan["algorithm_id"],
                "baseline": plan["baseline_algorithm_id"],
                "noise_levels": noise_levels,
                "seeds": seeds,
                "supports_hypothesis": support,
                "delta_table": delta_table,
                "revision_round": request.revision_round,
            },
            summary=(
                f"RESEARCH 完成：{plan['algorithm_id']} vs {plan['baseline_algorithm_id']}，"
                f"{len(noise_levels)} 个噪声档 × {len(seeds)} 个种子，"
                f"假设{'支持' if support else '未支持'}"
            ),
        )

    # ------------------------------------------------------------------ 内部
    def _sanitize_plan(
        self, plan: dict[str, Any], context: ModuleContext, *, revision_round: int
    ) -> dict[str, Any]:
        try:
            benchmarks = context.tools.call("list_benchmarks", "RESEARCH")
        except Exception:  # noqa: BLE001
            benchmarks = [BENCHMARK]
        if plan.get("benchmark_id") not in benchmarks:
            plan["benchmark_id"] = BENCHMARK
        if plan.get("algorithm_id") not in ALLOWED_ALGORITHMS:
            plan["algorithm_id"] = "double_q_learning"
        if plan.get("baseline_algorithm_id") not in ALLOWED_ALGORITHMS:
            plan["baseline_algorithm_id"] = "q_learning"
        if plan["algorithm_id"] == plan["baseline_algorithm_id"]:
            plan["baseline_algorithm_id"] = (
                "q_learning" if plan["algorithm_id"] == "double_q_learning" else "double_q_learning"
            )
        cfg = plan.get("config") or {}
        plan["config"] = {
            "num_actions": _clamp(cfg.get("num_actions", 8), 2, 16, int),
            "reward_noise_std": _clamp(cfg.get("reward_noise_std", 1.0), 0.0, 2.0, float),
            # 步数/学习率/探索率给下限，避免模型给出学不动的配置
            "num_steps": _clamp(cfg.get("num_steps", 3000), 3000, 8000, int),
            "alpha": _clamp(cfg.get("alpha", 0.1), 0.05, 0.5, float),
            "epsilon": _clamp(cfg.get("epsilon", 0.1), 0.05, 0.3, float),
        }
        noise_levels = plan.get("noise_levels") or DEFAULT_NOISE_LEVELS
        cleaned: list[float] = []
        for value in noise_levels[:3]:
            try:
                cleaned.append(_clamp(float(value), 0.0, 2.0, float))
            except (TypeError, ValueError):
                continue
        plan["noise_levels"] = sorted(set(cleaned)) or DEFAULT_NOISE_LEVELS
        seeds = plan.get("seeds") or [0, 1, 2]
        valid = [int(s) for s in seeds if str(s).lstrip("-").isdigit()][:5]
        if revision_round > 0:
            # 修改轮自动加强证据：补种子、加步数
            valid = sorted(set(valid + [99]))[:6]
            plan["config"]["num_steps"] = int(min(8000, plan["config"]["num_steps"] * 1.5))
        plan["seeds"] = valid or [0, 1, 2]
        return plan

    async def _run(
        self,
        context: ModuleContext,
        request: ModuleRequest,
        algorithm_id: str,
        config: dict[str, Any],
        seeds: list[int],
    ) -> dict[str, Any]:
        return await context.tools.acall(
            "run_benchmark",
            "RESEARCH",
            benchmark_id=BENCHMARK,
            algorithm_id=algorithm_id,
            project_id=request.project_id,
            config=config,
            seeds=seeds,
            module_id="RESEARCH",
        )

    @staticmethod
    def _delta_table(
        runs: list[dict[str, Any]], candidate: str, baseline: str
    ) -> list[dict[str, Any]]:
        table = []
        for noise in sorted({run["noise"] for run in runs}):
            cand = next(
                (r for r in runs if r["algorithm"] == candidate and r["noise"] == noise), None
            )
            base = next(
                (r for r in runs if r["algorithm"] == baseline and r["noise"] == noise), None
            )
            if not cand or not base:
                continue
            cand_bias = float(cand["aggregate"].get("overestimation_bias_mean", 0) or 0)
            base_bias = float(base["aggregate"].get("overestimation_bias_mean", 0) or 0)
            cand_rmse = float(cand["aggregate"].get("q_rmse_mean", 0) or 0)
            base_rmse = float(base["aggregate"].get("q_rmse_mean", 0) or 0)
            table.append(
                {
                    "noise": noise,
                    "candidate_bias": round(cand_bias, 6),
                    "baseline_bias": round(base_bias, 6),
                    "bias_delta": round(cand_bias - base_bias, 6),
                    "candidate_rmse": round(cand_rmse, 6),
                    "baseline_rmse": round(base_rmse, 6),
                    "rmse_delta": round(cand_rmse - base_rmse, 6),
                }
            )
        return table

    def _package_markdown(
        self,
        plan: dict[str, Any],
        base_config: dict[str, Any],
        noise_levels: list[float],
        seeds: list[int],
        runs: list[dict[str, Any]],
        delta_table: list[dict[str, Any]],
        analysis: dict[str, Any],
        inputs: list[dict[str, str]],
        revision_tasks: list[dict[str, Any]],
        manifest_md: str,
    ) -> str:
        rows = ["| 噪声 | 候选 bias | 基线 bias | bias 差 | 候选 RMSE | 基线 RMSE |", "|---|---:|---:|---:|---:|---:|"]
        for item in delta_table:
            rows.append(
                f"| {item['noise']} | {item['candidate_bias']} | {item['baseline_bias']} | "
                f"{item['bias_delta']} | {item['candidate_rmse']} | {item['baseline_rmse']} |"
            )

        # 逐种子明细：直接来自 benchmark 的 per_seed，不做二次加工
        seed_rows = [
            "| 算法 | 噪声 | seed | bias | Q 值 RMSE | 策略收益 | 收敛步 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for run in runs:
            for row in run.get("per_seed", []):
                seed_rows.append(
                    f"| {run['algorithm']} | {run['noise']} | {row.get('seed')} | "
                    f"{row.get('overestimation_bias')} | {row.get('q_rmse')} | "
                    f"{row.get('policy_return')} | {row.get('convergence_step')} |"
                )

        definitions = f"""## 定义与初始化
- 环境：Gaussian bandit，`Q*(a)` 为各动作真实均值，由 `GaussianBandit` 用 `random.Random(seed)`
  在 `[-1, 1]` 上生成，实验全程不变。
- 估计表初始化：`Q(0)=0`，Double Q 的两张表 `Q1(0)=Q2(0)=0`。
- 动作选择：ε-greedy，ε={base_config['epsilon']}；Double Q 用 `argmax_a (Q1(a)+Q2(a))/2`。
- 更新（α={base_config['alpha']}）：
  - Q-learning：`Q(a) ← Q(a) + α[r − Q(a)]`
  - Double Q-learning：以 0.5 概率 `Q1(a) ← Q1(a) + α[r − Q1(a)]`，否则
    `Q2(a) ← Q2(a) + α[r − Q2(a)]`（bandit 无自举，双估计器只体现在两表独立更新）
- 指标：`bias = Q̂(â) − Q*(â)`（â 为贪心动作）；`RMSE = sqrt(mean_a (Q̂(a) − Q*(a))^2)`，
  在第 {base_config['num_steps']} 步计算；收敛步定义为 RMSE 首次进入 0.15 且此后不再超过 0.225 的步数，未收敛记 -1。
- 聚合顺序：先按 seed 计算指标，再对 seed 求均值与总体标准差；`seed_count` 为实际运行种子数。"""

        pseudocode = f"""## 伪代码
```text
for algorithm in {{q_learning, double_q_learning}}:
    for noise in {noise_levels}:
        for seed in {seeds}:
            rng = Random(seed); env = GaussianBandit(num_actions, noise, rng)
            Q = zeros(num_actions)          # DQL: Q1, Q2
            for step in 1..{base_config['num_steps']}:
                a = eps_greedy(Q, eps={base_config['epsilon']})
                r = env.step(a)
                Q[a] += {base_config['alpha']} * (r - Q[a])   # DQL: 随机更新 Q1 或 Q2
            record bias, RMSE, policy_return
aggregate over seeds, compare candidate vs baseline per noise level
```
"""

        revision_section = ""
        if revision_tasks:
            revision_section = "\n## 本轮修改对应\n" + "\n".join(
                f"- [{t.get('severity', 'major')}] {t.get('description', '')} → "
                f"{t.get('required_action', '')}"
                for t in revision_tasks
            )
        response = analysis.get("revision_response") or []
        response_section = ""
        if response:
            response_section = "\n## 问题处理说明\n" + "\n".join(
                f"- {r.get('issue', '')}：{r.get('how_addressed', '')}" for r in response
            )
        return "\n".join(
            [
                "# Research Package",
                "",
                f"## 假设\n{plan.get('hypothesis')}",
                "",
                "## 实验设计",
                f"- Benchmark：`{BENCHMARK}`（Gaussian bandit，真实 Q 值可计算）",
                f"- 候选：`{plan['algorithm_id']}`；基线：`{plan['baseline_algorithm_id']}`",
                f"- 基础配置：`{json.dumps(base_config, ensure_ascii=False)}`",
                f"- 噪声档：{noise_levels}；随机种子：{seeds}",
                f"- 设计理由：{plan.get('rationale', '')}",
                "",
                definitions,
                "",
                pseudocode,
                "",
                "## 真实结果（不同噪声档）",
                *rows,
                "",
                "## 逐种子结果",
                *seed_rows,
                "",
                manifest_md,
                "",
                "## 分析",
                f"- 结论：{'支持假设' if analysis.get('supports_hypothesis') else '不支持假设'}",
                f"- 解释：{analysis.get('interpretation', '')}",
                "- 局限：" + ("；".join(str(c) for c in analysis.get("caveats", [])) or "未提供"),
                "- 下一步：" + ("；".join(str(n) for n in analysis.get("next_steps", [])) or "未提供"),
                revision_section,
                response_section,
                "",
                "## 上游输入",
                "\n".join(f"- {i['artifact_type']}: {i['artifact_id']}" for i in inputs) or "- 无",
                "",
                "> 全部数值来自 `run_benchmark` 的真实执行结果，可用 artifacts 中的原始 CSV 复算。",
            ]
        )


def _clamp(value: Any, low: float, high: float, cast: type) -> Any:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = low
    return cast(max(low, min(high, number)))


def _confidence(payload: dict[str, Any]) -> float | None:
    try:
        return max(0.0, min(1.0, float(payload.get("confidence"))))
    except (TypeError, ValueError):
        return None
