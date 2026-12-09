"""Q-learning 与 Double Q-learning 的最小实现（纯标准库，确定性）。"""

from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class QLearning:
    num_actions: int
    alpha: float = 0.1
    epsilon: float = 0.1
    rng: random.Random = field(default_factory=random.Random)
    q: list[float] = field(init=False)

    name = "q_learning"

    def __post_init__(self) -> None:
        self.q = [0.0] * self.num_actions

    def act(self) -> int:
        if self.rng.random() < self.epsilon:
            return self.rng.randrange(self.num_actions)
        return max(range(self.num_actions), key=lambda i: self.q[i])

    def update(self, action: int, reward: float) -> None:
        self.q[action] += self.alpha * (reward - self.q[action])

    def values(self) -> list[float]:
        return list(self.q)


@dataclass
class DoubleQLearning:
    num_actions: int
    alpha: float = 0.1
    epsilon: float = 0.1
    rng: random.Random = field(default_factory=random.Random)
    q1: list[float] = field(init=False)
    q2: list[float] = field(init=False)

    name = "double_q_learning"

    def __post_init__(self) -> None:
        self.q1 = [0.0] * self.num_actions
        self.q2 = [0.0] * self.num_actions

    def _mean_values(self) -> list[float]:
        return [(a + b) / 2.0 for a, b in zip(self.q1, self.q2, strict=True)]

    def act(self) -> int:
        if self.rng.random() < self.epsilon:
            return self.rng.randrange(self.num_actions)
        values = self._mean_values()
        return max(range(self.num_actions), key=lambda i: values[i])

    def update(self, action: int, reward: float) -> None:
        # bandit 场景没有下一状态，Double Q 的双估计器体现为：
        # 随机选择一张表用观测回报更新，动作选择用两表均值。
        # 注意不能把另一张表当作目标值，否则会形成正反馈并发散。
        if self.rng.random() < 0.5:
            self.q1[action] += self.alpha * (reward - self.q1[action])
        else:
            self.q2[action] += self.alpha * (reward - self.q2[action])

    def values(self) -> list[float]:
        return self._mean_values()


ALGORITHMS: dict[str, type[QLearning] | type[DoubleQLearning]] = {
    "q_learning": QLearning,
    "double_q_learning": DoubleQLearning,
}
