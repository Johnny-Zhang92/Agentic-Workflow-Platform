# Sutton & Barto (2018) Reinforcement Learning: An Introduction (2nd ed.)

第 6.7 节 Maximization Bias 用两阶段 MDP 举例：状态 A 左转进入 B（K 个动作，均值 -0.1），右转终止得 0；Q*(A,left)=-0.1 < Q*(A,right)=0。

关键点：Q-learning 会高估 B 中动作价值，导致在 A 处错误选择 Left。
