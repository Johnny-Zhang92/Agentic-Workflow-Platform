# Research Package

## 假设
在8臂tabular Gaussian bandit、真实Q值[-1,1]已知、num_steps=4000、alpha=0.1、epsilon=0.1下：H1，按预定义偏差口径，Double Q相对Q-learning的配对偏差抑制量在奖励噪声标准差2.0档大于0.5档，否则H1被反驳；H2，同环境同种子配对时，Double Q降低偏差不导致Q值RMSE系统性增大，若配对RMSE一致变差则H2被反驳；H3，全动作、max动作、贪心/被选动作三类偏差口径下算法比较方向一致，若反转则口径敏感性成立。仅两档噪声和种子0/1/2，趋势仅作初步证据。

## 实验设计
- Benchmark：`q_learning_maximization_bias`（Gaussian bandit，真实 Q 值可计算）
- 候选：`double_q_learning`；基线：`q_learning`
- 基础配置：`{"num_actions": 8, "num_steps": 4000, "alpha": 0.1, "epsilon": 0.1}`
- 噪声档：[0.5, 2.0]；随机种子：[0, 1, 2]
- 设计理由：按上游IDEA_DOSSIER与IDEA_ASSESSMENT固定8臂、4000步、alpha=0.1、epsilon=0.1、噪声0.5与2.0、种子0/1/2；config以0.5为基准档，实际按noise_levels两档执行；Q-learning与Double Q-learning共用奖励序列、探索、初始化规则和种子；预定义Double Q双表聚合、动作选择、随机更新侧规则及三类偏差口径；不引入材料外实验数值，未提供来源。

## 定义与初始化
- 环境：Gaussian bandit，`Q*(a)` 为各动作真实均值，由 `GaussianBandit` 用 `random.Random(seed)`
  在 `[-1, 1]` 上生成，实验全程不变。
- 估计表初始化：`Q(0)=0`，Double Q 的两张表 `Q1(0)=Q2(0)=0`。
- 动作选择：ε-greedy，ε=0.1；Double Q 用 `argmax_a (Q1(a)+Q2(a))/2`。
- 更新（α=0.1）：
  - Q-learning：`Q(a) ← Q(a) + α[r − Q(a)]`
  - Double Q-learning：以 0.5 概率 `Q1(a) ← Q1(a) + α[r − Q1(a)]`，否则
    `Q2(a) ← Q2(a) + α[r − Q2(a)]`（bandit 无自举，双估计器只体现在两表独立更新）
- 指标：`bias = Q̂(â) − Q*(â)`（â 为贪心动作）；`RMSE = sqrt(mean_a (Q̂(a) − Q*(a))^2)`，
  在第 4000 步计算；收敛步定义为 RMSE 首次进入 0.15 且此后不再超过 0.225 的步数，未收敛记 -1。
- 聚合顺序：先按 seed 计算指标，再对 seed 求均值与总体标准差；`seed_count` 为实际运行种子数。

## 伪代码
```text
for algorithm in {q_learning, double_q_learning}:
    for noise in [0.5, 2.0]:
        for seed in [0, 1, 2]:
            rng = Random(seed); env = GaussianBandit(num_actions, noise, rng)
            Q = zeros(num_actions)          # DQL: Q1, Q2
            for step in 1..4000:
                a = eps_greedy(Q, eps=0.1)
                r = env.step(a)
                Q[a] += 0.1 * (r - Q[a])   # DQL: 随机更新 Q1 或 Q2
            record bias, RMSE, policy_return
aggregate over seeds, compare candidate vs baseline per noise level
```


## 真实结果（不同噪声档）
| 噪声 | 候选 bias | 基线 bias | bias 差 | 候选 RMSE | 基线 RMSE |
|---|---:|---:|---:|---:|---:|
| 0.5 | 0.077743 | 0.100892 | -0.023149 | 0.09181 | 0.12037 |
| 2.0 | 0.315028 | 0.414057 | -0.099029 | 0.48738 | 0.621702 |

## 逐种子结果
| 算法 | 噪声 | seed | bias | Q 值 RMSE | 策略收益 | 收敛步 |
|---|---:|---:|---:|---:|---:|---:|
| double_q_learning | 0.5 | 0 | 0.203223 | 0.11072 | 0.688844 | 35 |
| double_q_learning | 0.5 | 1 | 0.063802 | 0.060361 | 0.694867 | 28 |
| double_q_learning | 0.5 | 2 | -0.033795 | 0.104348 | 0.895655 | 51 |
| double_q_learning | 2.0 | 0 | 0.812907 | 0.488168 | 0.688844 | -1 |
| double_q_learning | 2.0 | 1 | 0.257061 | 0.453462 | 0.527549 | -1 |
| double_q_learning | 2.0 | 2 | -0.124884 | 0.520511 | 0.912069 | -1 |
| q_learning | 0.5 | 0 | 0.255683 | 0.127177 | 0.688844 | 68 |
| q_learning | 0.5 | 1 | 0.098907 | 0.08613 | 0.694867 | 23 |
| q_learning | 0.5 | 2 | -0.051913 | 0.147802 | 0.912069 | 31 |
| q_learning | 2.0 | 0 | 0.999786 | 0.53308 | 0.567597 | -1 |
| q_learning | 2.0 | 1 | 0.395673 | 0.562007 | 0.527549 | -1 |
| q_learning | 2.0 | 2 | -0.153287 | 0.770019 | 0.895655 | -1 |

## Artifact 清单
| Artifact | 类型 | 用途 |
|---|---|---|
| （本文件） | RESEARCH_PACKAGE | 研究包汇总 |
| art_17e4f74f | METHOD | 方法描述 |
| art_20bc4b3f | SOURCE_CODE | 算法实现（可直接复算） |
| art_fd883fe7 | EXPERIMENT_CONFIG | 实验配置与逐次运行记录 |
| art_268dabd4 | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_66d613e0 | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_93b914c8 | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_48fc2d93 | EXPERIMENT_LOG | summary.md（真实执行输出） |
| art_e92cebde | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_3f08ad24 | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_353a2d79 | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_cd29c2fa | EXPERIMENT_LOG | summary.md（真实执行输出） |
| art_d5628dc4 | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_3aee31c2 | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_9ec45f1f | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_92351d09 | EXPERIMENT_LOG | summary.md（真实执行输出） |
| art_14a52fce | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_49858244 | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_1ea23e22 | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_f993beec | EXPERIMENT_LOG | summary.md（真实执行输出） |

## 分析
- 结论：不支持假设
- 解释：H1得到支持：噪声2.0档的Double Q相对Q-learning偏差抑制量为0.099029，大于噪声0.5档的0.023149。H2得到支持：给定两档噪声、种子0/1/2的6个配对中，Double Q的Q值RMSE相对Q-learning均更低，未出现配对RMSE系统性变差。H3无法依据现有指标判定：输入未提供全动作、max动作、贪心/被选动作三类偏差口径的分解结果，因此不能确认三类口径方向一致或口径敏感性成立。总体不标记为完全支持，原因是H3证据不足。
- 局限：H3所需的全动作、max动作、贪心/被选动作三类偏差口径未提供。；仅有噪声0.5与2.0两档，且每档仅种子0/1/2，趋势仅作初步证据。；未提供预定义偏差口径的完整定义说明。
- 下一步：补充全动作、max动作、贪心/被选动作三类偏差口径的同种子配对结果。；明确并报告预定义偏差口径的计算定义。；增加更多噪声档与随机种子，并报告配对差异的统计不确定性。


## 问题处理说明
- 上一轮审稿要求：无：无上一轮审稿意见需要逐条回应；本轮仅依据给定真实指标进行判定。

## 上游输入
- IDEA_DOSSIER: art_d47dcce2
- IDEA_ASSESSMENT: art_daf9526b

> 全部数值来自 `run_benchmark` 的真实执行结果，可用 artifacts 中的原始 CSV 复算。