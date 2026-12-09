# van Hasselt (2010) Double Q-learning

提出用两个独立的 Q 表交替更新，缓解 max 运算带来的过估计偏差。

关键点：max of noisy estimates 有正偏差；Double Estimator 用一张表选动作、另一张表估值。
