# van Hasselt, Guez & Silver (2016) Deep RL with Double Q-learning

把 Double Q 思想用到 DQN，在 Atari 上验证过估计问题与改进。

关键点：DQN 的 max 操作同样过估计；Double DQN 用 online 网络选动作、target 网络估值。
