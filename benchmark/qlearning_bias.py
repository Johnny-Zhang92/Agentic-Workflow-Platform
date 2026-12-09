"""ARP-CASE-001：Q-learning Maximization Bias 基准实验。

两阶段 MDP：
    状态 A：Left → 奖励 0 进入 B；Right → 奖励 0 终止。
    状态 B：K 个动作，奖励 ~ N(mu, sigma^2)，取后终止。
    因此 Q*(A,Right)=0 > Q*(A,Left)=mu（mu=-0.1），最优动作是 Right。

对比 Tabular Q-learning 与 Double Q-learning；输出真实指标与理论偏差。
用法：
    python qlearning_bias.py --K 10 --sigma 1.0 --episodes 300 --runs 1000 --out results
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path


# ---------------------------------------------------------------- 理论偏差
def _phi(z: float) -> float:
    return math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)


def _Phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def theoretical_bias(K: int, sigma: float, grid: int = 4000) -> float:
    """B(K, sigma) = sigma * K * ∫ z φ(z) Φ(z)^{K-1} dz（数值积分）。"""
    lo, hi = -6.0, 6.0
    step = (hi - lo) / grid
    total = 0.0
    for i in range(grid):
        z = lo + (i + 0.5) * step
        total += z * _phi(z) * (_Phi(z) ** (K - 1))
    return sigma * K * total * step


# ---------------------------------------------------------------- 环境
class TwoStageBandit:
    def __init__(self, k: int, mu: float, sigma: float, rng: random.Random) -> None:
        self.k = k
        self.mu = mu
        self.sigma = sigma
        self.rng = rng

    def step_b(self, action: int) -> float:
        return self.rng.gauss(self.mu, self.sigma)


# ---------------------------------------------------------------- 算法
class QLearning:
    def __init__(self, k: int, alpha: float, eps: float, gamma: float, rng: random.Random) -> None:
        self.k = k
        self.alpha = alpha
        self.eps = eps
        self.gamma = gamma
        self.rng = rng
        self.qa = [0.0, 0.0]
        self.qb = [0.0] * k

    def act_a(self) -> int:
        if self.rng.random() < self.eps:
            return self.rng.randrange(2)
        return 0 if self.qa[0] > self.qa[1] else 1

    def act_b(self) -> int:
        if self.rng.random() < self.eps:
            return self.rng.randrange(self.k)
        return max(range(self.k), key=lambda i: self.qb[i])

    def update_b(self, action: int, reward: float) -> None:
        self.qb[action] += self.alpha * (reward - self.qb[action])

    def update_a(self, action: int, reward: float) -> None:
        target = reward if action == 1 else reward + self.gamma * max(self.qb)
        self.qa[action] += self.alpha * (target - self.qa[action])

    def greedy_right(self) -> bool:
        return self.qa[1] >= self.qa[0]

    def bias(self, mu: float) -> float:
        return max(self.qb) - mu


class DoubleQLearning(QLearning):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.q1b = [0.0] * self.k
        self.q2b = [0.0] * self.k

    def _mean_b(self) -> list[float]:
        return [(a + b) / 2 for a, b in zip(self.q1b, self.q2b, strict=True)]

    def act_b(self) -> int:
        if self.rng.random() < self.eps:
            return self.rng.randrange(self.k)
        values = self._mean_b()
        return max(range(self.k), key=lambda i: values[i])

    def update_b(self, action: int, reward: float) -> None:
        if self.rng.random() < 0.5:
            self.q1b[action] += self.alpha * (reward - self.q1b[action])
        else:
            self.q2b[action] += self.alpha * (reward - self.q2b[action])

    def update_a(self, action: int, reward: float) -> None:
        values = self._mean_b()
        if action == 1:
            self.qa[1] += self.alpha * (reward - self.qa[1])
        else:
            target = reward + self.gamma * max(values)
            self.qa[0] += self.alpha * (target - self.qa[0])

    def bias(self, mu: float) -> float:
        return max(self._mean_b()) - mu


# ---------------------------------------------------------------- 实验
def run_single(agent_cls, env: TwoStageBandit, episodes: int, rng: random.Random) -> dict:
    agent = agent_cls(env.k, 0.1, 0.1, 1.0, rng)
    for _ in range(episodes):
        a = agent.act_a()
        if a == 1:
            agent.update_a(1, 0.0)
            continue
        arm = agent.act_b()
        reward = env.step_b(arm)
        agent.update_b(arm, reward)
        agent.update_a(0, 0.0)  # bootstrap 使用更新后的 B 表
    return {"greedy_right": agent.greedy_right(), "bias": agent.bias(env.mu)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--K", type=int, default=10)
    parser.add_argument("--mu", type=float, default=-0.1)
    parser.add_argument("--sigma", type=float, default=1.0)
    parser.add_argument("--episodes", type=int, default=300)
    parser.add_argument("--runs", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", default="results")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    rows: list[dict] = []
    summaries: list[dict] = []
    for algorithm, cls in (("q_learning", QLearning), ("double_q_learning", DoubleQLearning)):
        right = 0
        bias_sum = 0.0
        for run in range(args.runs):
            env = TwoStageBandit(args.K, args.mu, args.sigma, rng)
            metrics = run_single(cls, env, args.episodes, rng)
            right += 1 if metrics["greedy_right"] else 0
            bias_sum += metrics["bias"]
            rows.append({"algorithm": algorithm, "run": run, "greedy_right": int(metrics["greedy_right"]), "bias": round(metrics["bias"], 6)})
        summaries.append(
            {
                "algorithm": algorithm,
                "runs": args.runs,
                "optimal_action_rate": round(right / args.runs, 6),
                "mean_bias": round(bias_sum / args.runs, 6),
            }
        )

    bias_theory = theoretical_bias(args.K, args.sigma)
    summary = {
        "benchmark_id": "q_learning_maximization_bias",
        "params": {"K": args.K, "mu": args.mu, "sigma": args.sigma, "episodes": args.episodes, "runs": args.runs, "seed": args.seed},
        "algorithms": summaries,
        "theory_bias_static_max": round(bias_theory, 6),
    }
    (out / "results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    with (out / "raw_runs.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["algorithm", "run", "greedy_right", "bias"])
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Q-learning Maximization Bias 基准结果",
        "",
        f"- K={args.K}, mu={args.mu}, sigma={args.sigma}, episodes={args.episodes}, runs={args.runs}",
        f"- 理论静态最大值偏差 B(K,σ) ≈ {bias_theory:.4f}",
        "",
        "| 算法 | 最优动作率 | 平均偏差 |",
        "|---|---:|---:|",
    ]
    for item in summary["algorithms"]:
        lines.append(f"| {item['algorithm']} | {item['optimal_action_rate']:.3f} | {item['mean_bias']:.4f} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({"status": "ok", "metrics": {item["algorithm"]: {"optimal_action_rate": item["optimal_action_rate"], "mean_bias": item["mean_bias"]} for item in summary["algorithms"]}, "theory_bias": round(bias_theory, 6)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
