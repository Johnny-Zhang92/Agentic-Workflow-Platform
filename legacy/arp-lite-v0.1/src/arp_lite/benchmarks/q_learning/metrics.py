"""q_learning benchmark 的指标计算（全部对照 Ground Truth）。"""

from __future__ import annotations

import math
import statistics
from typing import Any, Iterable

from arp_lite.benchmarks.q_learning.environment import GaussianBandit


def q_rmse(q_values: list[float], true_q: list[float]) -> float:
    if len(q_values) != len(true_q):
        raise ValueError("q_values 与 true_q 长度不一致")
    return math.sqrt(sum((q - t) ** 2 for q, t in zip(q_values, true_q, strict=True)) / len(q_values))


def overestimation_bias(q_values: list[float], true_q: list[float]) -> float:
    """贪心动作上的估计值与其真实值之差；正值表示过估计。"""
    greedy = max(range(len(q_values)), key=lambda i: q_values[i])
    return q_values[greedy] - true_q[greedy]


def policy_return(q_values: list[float], true_q: list[float]) -> float:
    greedy = max(range(len(q_values)), key=lambda i: q_values[i])
    return true_q[greedy]


def optimal_action_rate(actions: Iterable[int], optimal: int) -> float:
    actions = list(actions)
    if not actions:
        return 0.0
    return sum(1 for a in actions if a == optimal) / len(actions)


def convergence_step(rmse_trace: list[float], tolerance: float = 0.15) -> int:
    """首次进入容差且此后不再显著反弹的步数；未收敛返回 -1。"""
    for index, value in enumerate(rmse_trace):
        if value <= tolerance and all(v <= tolerance * 1.5 for v in rmse_trace[index:]):
            return index
    return -1


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """跨 seed 汇总：均值、标准差、最优策略收益均值。"""
    if not rows:
        return {}
    keys = ["overestimation_bias", "q_rmse", "policy_return", "optimal_action_rate", "convergence_step"]
    out: dict[str, Any] = {"seed_count": len(rows)}
    for key in keys:
        values = [float(row[key]) for row in rows if key in row]
        if not values:
            continue
        out[f"{key}_mean"] = round(statistics.fmean(values), 6)
        out[f"{key}_std"] = round(statistics.pstdev(values), 6) if len(values) > 1 else 0.0
    return out


def compare_to_optimal(env: GaussianBandit, q_values: list[float]) -> dict[str, float]:
    return {
        "overestimation_bias": round(overestimation_bias(q_values, env.true_q), 6),
        "q_rmse": round(q_rmse(q_values, env.true_q), 6),
        "policy_return": round(policy_return(q_values, env.true_q), 6),
        "optimal_value": round(env.optimal_value(), 6),
    }
