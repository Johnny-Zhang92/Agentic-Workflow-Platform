"""q_learning_maximization_bias 的环境：带真实 Q 值的 Gaussian bandit。

每步选择一个动作，获得 reward = q*(a) + N(0, noise_std^2)。
q* 固定（由 seed 决定），因此可以精确计算 Ground Truth：
过估计偏差、Q 值 RMSE、最优策略收益。
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class GaussianBandit:
    num_actions: int
    reward_noise_std: float
    rng: random.Random

    def __post_init__(self) -> None:
        if self.num_actions < 2:
            raise ValueError("num_actions 至少为 2")
        if self.reward_noise_std < 0:
            raise ValueError("reward_noise_std 不能为负")
        self.true_q: list[float] = [
            round(self.rng.uniform(-1.0, 1.0), 6) for _ in range(self.num_actions)
        ]

    def step(self, action: int) -> float:
        if not 0 <= action < self.num_actions:
            raise ValueError(f"非法动作：{action}")
        return self.true_q[action] + self.rng.gauss(0.0, self.reward_noise_std)

    def optimal_action(self) -> int:
        return max(range(self.num_actions), key=lambda i: self.true_q[i])

    def optimal_value(self) -> float:
        return max(self.true_q)

    def expected_value(self, action: int) -> float:
        return self.true_q[action]
