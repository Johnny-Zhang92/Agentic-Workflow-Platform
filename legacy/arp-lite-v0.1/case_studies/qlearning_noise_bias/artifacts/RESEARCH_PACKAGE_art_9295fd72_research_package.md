# Research Package

## 假设
主口径C_all下D在2.0档大于0.5档；H2配对RMSE不系统性变差；H3三口径方向一致

## 实验设计
- Benchmark：`q_learning_maximization_bias`（Gaussian bandit，真实 Q 值可计算）
- 候选：`double_q_learning`；基线：`q_learning`
- 基础配置：`{"num_actions": 8, "num_steps": 6000, "alpha": 0.1, "epsilon": 0.1}`
- 噪声档：[0.5, 2.0]；随机种子：[0, 1, 2, 99]
- 设计理由：预定义B/C；统一D符号；补全DQ更新与策略；两噪声三seed仅初步趋势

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
  在第 6000 步计算；收敛步定义为 RMSE 首次进入 0.15 且此后不再超过 0.225 的步数，未收敛记 -1。
- 聚合顺序：先按 seed 计算指标，再对 seed 求均值与总体标准差；`seed_count` 为实际运行种子数。

## 伪代码
```text
for algorithm in {q_learning, double_q_learning}:
    for noise in [0.5, 2.0]:
        for seed in [0, 1, 2, 99]:
            rng = Random(seed); env = GaussianBandit(num_actions, noise, rng)
            Q = zeros(num_actions)          # DQL: Q1, Q2
            for step in 1..6000:
                a = eps_greedy(Q, eps=0.1)
                r = env.step(a)
                Q[a] += 0.1 * (r - Q[a])   # DQL: 随机更新 Q1 或 Q2
            record bias, RMSE, policy_return
aggregate over seeds, compare candidate vs baseline per noise level
```


## 真实结果（不同噪声档）
| 噪声 | 候选 bias | 基线 bias | bias 差 | 候选 RMSE | 基线 RMSE |
|---|---:|---:|---:|---:|---:|
| 0.5 | 0.000738 | -0.08831 | 0.089048 | 0.097888 | 0.123334 |
| 2.0 | 0.002848 | -0.251997 | 0.254845 | 0.425972 | 0.631706 |

## 逐种子结果
| 算法 | 噪声 | seed | bias | Q 值 RMSE | 策略收益 | 收敛步 |
|---|---:|---:|---:|---:|---:|---:|
| double_q_learning | 0.5 | 0 | -0.02691 | 0.07283 | 0.688844 | 35 |
| double_q_learning | 0.5 | 1 | -0.014449 | 0.086945 | 0.694867 | 28 |
| double_q_learning | 0.5 | 2 | -0.044233 | 0.145385 | 0.895655 | 51 |
| double_q_learning | 0.5 | 99 | 0.088546 | 0.086394 | 0.519755 | 35 |
| double_q_learning | 2.0 | 0 | -0.107082 | 0.309042 | 0.688844 | -1 |
| double_q_learning | 2.0 | 1 | -0.055484 | 0.412847 | 0.694867 | -1 |
| double_q_learning | 2.0 | 2 | -0.180226 | 0.685716 | 0.895655 | -1 |
| double_q_learning | 2.0 | 99 | 0.354182 | 0.296282 | 0.519755 | -1 |
| q_learning | 0.5 | 0 | -0.13303 | 0.131065 | 0.688844 | 68 |
| q_learning | 0.5 | 1 | -0.127903 | 0.145104 | 0.577447 | 23 |
| q_learning | 0.5 | 2 | -0.077787 | 0.128756 | 0.912069 | 31 |
| q_learning | 0.5 | 99 | -0.01452 | 0.08841 | 0.519755 | 25 |
| q_learning | 2.0 | 0 | -0.12336 | 0.582411 | 0.022549 | -1 |
| q_learning | 2.0 | 1 | -0.515414 | 0.711217 | 0.577447 | -1 |
| q_learning | 2.0 | 2 | -0.311134 | 0.73401 | 0.912069 | -1 |
| q_learning | 2.0 | 99 | -0.058079 | 0.499187 | 0.519755 | -1 |

## Artifact 清单
| Artifact | 类型 | 用途 |
|---|---|---|
| （本文件） | RESEARCH_PACKAGE | 研究包汇总 |
| art_bf422c9f | METHOD | 方法描述 |
| art_b4af5eed | SOURCE_CODE | 算法实现（可直接复算） |
| art_ce47322d | EXPERIMENT_CONFIG | 实验配置与逐次运行记录 |
| art_f2e70c18 | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_a43f0703 | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_0b766862 | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_cdb5abfb | EXPERIMENT_LOG | summary.md（真实执行输出） |
| art_7d9e21fb | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_8db0c522 | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_2c5a9481 | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_6524b5d9 | EXPERIMENT_LOG | summary.md（真实执行输出） |
| art_673de49e | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_829d87ea | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_d89e12c1 | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_451721f2 | EXPERIMENT_LOG | summary.md（真实执行输出） |
| art_0b0f497b | EXPERIMENT_CONFIG | experiment_config.json（真实执行输出） |
| art_4e53b23b | RAW_DATA | raw_runs.csv（真实执行输出） |
| art_d1d89cc7 | RESULT_TABLE | metrics_by_seed.csv（真实执行输出） |
| art_cb9a4ffc | EXPERIMENT_LOG | summary.md（真实执行输出） |

## 分析
- 结论：不支持假设
- 解释：不支持假设。H1依赖主口径C_all下D在2.0档大于0.5档，但输入未提供C_all/C_max/C_greedy及D的精确定义；现有bias_delta为候选减基线，0.5档=0.089048、2.0档=0.254845；若按上一轮D_s=B_Q-B_DQ口径，则对应方向为负且2.0档不大于0.5档，方向与现有差值相反，无法核验H1。H2方面，聚合RMSE差值两档均为负（0.5档=-0.025446，2.0档=-0.205734），0.5档逐seed可见seed2的候选RMSE 0.145385高于基线0.128756，其他seed候选低于基线；但2.0档基线per_seed缺失，无法完成配对RMSE判断，故不能整体支持“不系统性变差”。H3三口径方向一致无法支持，因为未提供C_max/C_greedy结果。
- 局限：C_all/C_max/C_greedy规则未提供，主口径D无法定位。；bias为有符号还是绝对偏差、针对全动作/最大Q值/贪心动作未定义。；bias_delta符号与上一轮D_s=B_Q-B_DQ定义存在方向冲突，未统一前不能解释H1方向。；q_learning在noise=2.0的per_seed数据缺失，无法进行2.0档配对RMSE分析。；未提供C_max/C_greedy三口径结果，无法验证H3。；Double Q-learning更新公式、目标值使用另一张Q表方式及行为策略未提供，不能声称候选为标准Double Q-learning。
- 下一步：在Method中精确定义B与C_all/C_max/C_greedy，并据此重报表1与H1。；统一D_s与bias_delta符号口径，明确D_s=B_Q-B_DQ还是候选减基线，重算或重述H1。；补充q_learning在noise=2.0的per_seed结果以完成配对RMSE分析。；补充C_max/C_greedy两口径结果以验证H3方向一致性。；在Method中补全Double Q-learning更新公式、更新表选择、目标值构造和行为策略。；若上述定义与数据无法提供，删除bias方向性结论及H1，仅保留可定义的RMSE描述。

## 本轮修改对应
- [major] Method明确写“主偏差B口径为null，需预定义C_all/C_max/C_greedy”，但Results与Discussion仍报告并比较bias及bias差。由于核心指标B未定义，无法判断表1的bias数值含义，也无法核对H1的方向与结论。 → 在Method中给出B的精确定义（是有符号偏差还是绝对偏差、针对全动作/最大Q值/贪心动作中的哪一种），并给出C_all/C_max/C_greedy规则；据此重报表1与H1。若无法提供，删除bias比较与H1结论，仅保留可定义的RMSE描述。
- [major] Double Q-learning实现规则不完整：Method只给出Q1(0)=Q2(0)=0、以0.5概率更新Q1否则Q2、按(Q1+Q2)/2选动作，未给出更新目标值如何使用另一张Q表、更新方向及行为策略等细节，无法确认候选实现是标准Double Q-learning，也无法核对与Q-learning的算法差异。 → 在Method中补全Double Q-learning更新公式（包括目标值、更新表选择、动作选择规则）并与Q-learning并列；若材料缺失，则标null并声明不能声称候选为标准Double Q-learning，删除算法差异相关结论。
- [major] 符号口径矛盾：Method定义D_s(σ)=B_{Q,s}(σ)-B_{DQ,s}(σ)，正值表示Double Q偏差更低；Results说明表1 bias差为候选聚合bias减基线聚合bias。以0.5档为例，表1候选bias=0.000738、基线bias=-0.08831、bias差=0.089048；按D_s定义（基线减候选），其符号与表1“候选减基线”的0.089048相反，导致H1方向解释混乱。 → 统一D_s与表1差的符号，明确bias定义，并据此重算或重述H1；若无法统一，删除“偏差抑制/偏差更低/趋势”结论，仅报告无方向性描述。

## 问题处理说明
- Method明确写“主偏差B口径为null，需预定义C_all/C_max/C_greedy”，但Results与Discussion仍报告并比较bias及bias差。：本分析未采用bias方向支持H1；明确指出C_all/C_max/C_greedy与B定义缺失，H1不可验证。需在Method补定义后重报表1与H1，否则删除bias比较与H1结论。
- Double Q-learning实现规则不完整，未给出目标值如何使用另一张Q表、更新方向及行为策略等细节。：本分析不声称候选为标准Double Q-learning；将更新公式、更新表选择、目标值构造和行为策略缺失列为高优先级修订项。需补全公式并与Q-learning并列，否则标null并删除算法差异结论。
- 符号口径矛盾：D_s(σ)=B_{Q,s}(σ)-B_{DQ,s}(σ)与表1“候选减基线”的bias差符号相反，导致H1方向解释混乱。：本分析识别bias_delta_0.5=0.089048、bias_delta_2.0=0.254845为候选减基线；按上一轮D_s定义方向相反，故不支持H1。需统一符号口径后重算或重述H1，未统一前删除偏差抑制/偏差更低/趋势结论。

## 上游输入
- IDEA_DOSSIER: art_d47dcce2
- IDEA_ASSESSMENT: art_daf9526b

> 全部数值来自 `run_benchmark` 的真实执行结果，可用 artifacts 中的原始 CSV 复算。