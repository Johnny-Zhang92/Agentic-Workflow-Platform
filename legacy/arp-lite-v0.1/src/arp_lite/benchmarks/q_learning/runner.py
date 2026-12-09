"""q_learning_maximization_bias 的执行器：多随机种子、保存原始数据与指标。"""

from __future__ import annotations

import csv
import io
import random
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from arp_lite.benchmarks.q_learning.algorithms import ALGORITHMS
from arp_lite.benchmarks.q_learning.environment import GaussianBandit
from arp_lite.benchmarks.q_learning.metrics import (
    aggregate,
    compare_to_optimal,
    convergence_step,
    optimal_action_rate,
    q_rmse,
)
from arp_lite.core.contracts import ExperimentResult


class QLearningConfig(BaseModel):
    num_actions: int = Field(default=8, ge=2, le=1000)
    reward_noise_std: float = Field(default=1.0, ge=0.0, le=100.0)
    num_steps: int = Field(default=5000, ge=100, le=200_000)
    alpha: float = Field(default=0.1, gt=0.0, le=1.0)
    epsilon: float = Field(default=0.1, ge=0.0, le=1.0)
    rmse_sample_every: int = Field(default=50, ge=1, le=1000)


class QLearningBenchmarkRunner:
    benchmark_id = "q_learning_maximization_bias"

    def list_algorithms(self) -> list[str]:
        return sorted(ALGORITHMS)

    async def run(
        self,
        algorithm_id: str,
        config: dict[str, Any],
        seeds: list[int],
        *,
        project_id: str,
        artifact_store: Any,
        module_id: str = "RESEARCH",
        run_id: str | None = None,
    ) -> ExperimentResult:
        if algorithm_id not in ALGORITHMS:
            raise ValueError(f"未注册算法：{algorithm_id}")
        if not seeds:
            raise ValueError("seeds 不能为空")
        cfg = QLearningConfig(**config)
        algorithm_cls = ALGORITHMS[algorithm_id]

        rows: list[dict[str, Any]] = []
        raw_chunks: list[str] = []
        for seed in seeds:
            rng = random.Random(seed)
            env = GaussianBandit(cfg.num_actions, cfg.reward_noise_std, rng)
            agent = algorithm_cls(
                num_actions=cfg.num_actions,
                alpha=cfg.alpha,
                epsilon=cfg.epsilon,
                rng=random.Random(seed + 10_000),
            )
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(["step", "action", "reward", "q_rmse"])
            actions: list[int] = []
            rmse_trace: list[float] = []
            for step in range(cfg.num_steps):
                action = agent.act()
                reward = env.step(action)
                agent.update(action, reward)
                actions.append(action)
                if step % cfg.rmse_sample_every == 0:
                    rmse = q_rmse(agent.values(), env.true_q)
                    rmse_trace.append(rmse)
                    writer.writerow([step, action, round(reward, 6), round(rmse, 6)])
            raw_chunks.append(f"# seed={seed}\n{buffer.getvalue()}")

            metrics = compare_to_optimal(env, agent.values())
            tail = actions[len(actions) // 2 :]
            rows.append(
                {
                    "seed": seed,
                    **metrics,
                    "optimal_action_rate": round(optimal_action_rate(tail, env.optimal_action()), 6),
                    "convergence_step": convergence_step(rmse_trace),
                }
            )

        summary = aggregate(rows)
        config_ref = await artifact_store.put_text(
            project_id=project_id,
            artifact_type="EXPERIMENT_CONFIG",
            filename="experiment_config.json",
            content=(
                f'{{"benchmark_id": "{self.benchmark_id}", "algorithm_id": "{algorithm_id}", '
                f'"config": {cfg.model_dump_json()}, "seeds": {seeds}}}'
            ),
            created_by_module=module_id,
            created_by_run=run_id,
        )
        raw_ref = await artifact_store.put_text(
            project_id=project_id,
            artifact_type="RAW_DATA",
            filename="raw_runs.csv",
            content="".join(raw_chunks),
            created_by_module=module_id,
            created_by_run=run_id,
        )
        result_buffer = io.StringIO()
        writer = csv.DictWriter(result_buffer, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        result_ref = await artifact_store.put_text(
            project_id=project_id,
            artifact_type="RESULT_TABLE",
            filename="metrics_by_seed.csv",
            content=result_buffer.getvalue(),
            created_by_module=module_id,
            created_by_run=run_id,
        )
        summary_md = self._summary_markdown(algorithm_id, cfg, rows, summary)
        summary_ref = await artifact_store.put_text(
            project_id=project_id,
            artifact_type="EXPERIMENT_LOG",
            filename="summary.md",
            content=summary_md,
            created_by_module=module_id,
            created_by_run=run_id,
        )

        return ExperimentResult(
            benchmark_id=self.benchmark_id,
            algorithm_id=algorithm_id,
            config=cfg.model_dump(),
            seeds=list(seeds),
            status="completed",
            output_artifacts=[config_ref, raw_ref, result_ref, summary_ref],
            metrics={"aggregate": summary, "per_seed": rows},
            summary=(
                f"{algorithm_id} 在 {len(seeds)} 个种子上完成；"
                f"过估计偏差均值 {summary.get('overestimation_bias_mean')}"
            ),
        )

    @staticmethod
    def _summary_markdown(
        algorithm_id: str,
        cfg: QLearningConfig,
        rows: list[dict[str, Any]],
        summary: dict[str, Any],
    ) -> str:
        lines = [
            f"# Benchmark 结果：{algorithm_id}",
            "",
            f"- num_actions: {cfg.num_actions}",
            f"- reward_noise_std: {cfg.reward_noise_std}",
            f"- num_steps: {cfg.num_steps}",
            f"- alpha: {cfg.alpha}, epsilon: {cfg.epsilon}",
            f"- seeds: {[row['seed'] for row in rows]}",
            "",
            "## 指标（对照 Ground Truth）",
            "",
            "| 指标 | 均值 | 标准差 |",
            "|---|---:|---:|",
        ]
        for key, value in summary.items():
            if key.endswith("_mean"):
                base = key[: -len("_mean")]
                lines.append(f"| {base} | {value} | {summary.get(base + '_std', 0)} |")
        lines += [
            "",
            "## 逐种子结果",
            "",
            "| seed | bias | q_rmse | policy_return | convergence_step |",
            "|---:|---:|---:|---:|---:|",
        ]
        for row in rows:
            lines.append(
                f"| {row['seed']} | {row['overestimation_bias']} | {row['q_rmse']} | "
                f"{row['policy_return']} | {row['convergence_step']} |"
            )
        lines += ["", "> 原始数据见 raw_runs.csv；指标由 metrics_by_seed.csv 复算。"]
        return "\n".join(lines) + "\n"


def default_artifact_path(config: dict[str, Any], project_id: str) -> Path:
    return Path(config["paths"]["artifact_dir"]) / project_id
