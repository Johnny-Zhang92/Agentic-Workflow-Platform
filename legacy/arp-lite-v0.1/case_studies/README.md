# 真实案例：Q-learning 过估计偏差的噪声依赖

本目录是一次**真实跑完的科研流程产物**（模型为 OpenCode Go `deepseek-v4.1-flash`，
2026-12-09 在服务器 `/data1/zhanglihua/arp-lite` 上执行，项目 ID `case4`）。

它不是模板，也不是 mock：所有数值来自 `q_learning_maximization_bias` benchmark 的真实执行。

## 1. 一眼看懂的结果

研究假设：噪声越大，Double Q-learning 相对 Q-learning 的过估计偏差抑制越明显。

| 噪声 σ | 候选 bias | 基线 bias | bias 差（候选−基线） | 候选 RMSE | 基线 RMSE |
|---:|---:|---:|---:|---:|---:|
| 0.5 | 0.000738 | -0.088310 | 0.089048 | 0.097888 | 0.123334 |
| 2.0 | 0.002848 | -0.251997 | 0.254845 | 0.425972 | 0.631706 |

- 配置：8 动作，6000 步，α=0.1，ε=0.1，种子 0/1/2/99；
- 结论：高噪声档的偏差抑制量（0.255）大于低噪声档（0.089），假设方向得到数据支持；
- 但 Double Q 的 RMSE 并未更差（0.098 < 0.123、0.426 < 0.632），说明本例中不存在明显的偏差-方差代价。

## 2. 流程实际发生了什么

| 轮次 | 事件 | 结果 |
|---|---|---|
| 0 | IDEA → RESEARCH → WRITING → REVIEW | major_revision，6 个问题（缺代码/缺逐种子/口径不清） |
| 1 | RevisionTask 路由到 RESEARCH，重跑实验 + 重写论文 | major_revision |
| 2 | 再修一版 | major_revision，均分 0.427 |
| 收尾 | 达到 max_rounds=2，转 `HUMAN_DECISION` | 人工裁决 accept，备注“教学归档” |

最后一轮 11 条问题：6 major / 5 minor，目标模块 RESEARCH 5 条、WRITING 5 条、IDEA 1 条。
审稿人主要卡在三类：

1. **口径与符号**：`bias` 是有符号量，表里“bias 差”与正文 `D` 的符号约定不一致；
2. **可复现信息**：Q* 的生成方式、噪声是标准差还是方差、种子如何映射到环境；
3. **引用与结构**：没有外部文献来源，稿件里没有内嵌结果表，题名位置写着“未提供来源”。

这正好是一个适合课堂讨论的样本：**数据是真的，结论方向也对，但论文仍然不达标。**

## 3. 文件导航

| 文件 | 内容 |
|---|---|
| `artifacts/IDEA_DOSSIER_*.md` | 研究方案、可证伪假设、风险 |
| `artifacts/RESEARCH_PACKAGE_*.md` | 实验设计、定义、伪代码、逐噪声/逐种子结果、Artifact 清单 |
| `artifacts/METHOD_*.md` | 方法小节 |
| `artifacts/SOURCE_CODE_*.py` | 实际执行的 Q-learning / Double Q 实现 |
| `artifacts/RAW_DATA_*.csv` | 每步的原始记录（复算用） |
| `artifacts/MANUSCRIPT_*.md` | 三个版本的论文草稿 |
| `artifacts/CLAIM_LEDGER_*.json` | 论断 → 证据 Artifact 的对照，含 unverified 标记 |
| `artifacts/REVIEW_REPORT_*.md` / `REVIEW_DECISION_*.json` | 三位审稿人意见、主编决定、标准化问题 |
| `artifacts/REVISION_REPORT_*.md` | 每轮修改说明 |
| `artifacts_index.json` | 全量 Artifact 元数据（含 SHA256） |

## 4. 复现整条流程

```bash
cd autonomous-research-platform-lite
export PATH="$HOME/.local/bin:$PATH"

uv run arp-lite pipeline \
  --project-id my_case_001 \
  --idea "在真实 Q 值已知的 Gaussian bandit 上定量测量 Double Q-learning 相对 Q-learning 的过估计偏差抑制是否随奖励噪声增大而增强" \
  --background "动作数 8，Q* ∈ [-1,1]，噪声档 0.5/2.0，种子 0/1/2，num_steps=4000，alpha=0.1，epsilon=0.1"

uv run arp-lite status --project-id my_case_001
uv run arp-lite artifacts --project-id my_case_001
uv run arp-lite resolve --project-id my_case_001 --decision accept --note "人工确认"
```

耗时参考：一次完整运行（2 轮修改）约 20–25 分钟、30–35 次模型调用。

## 5. 给学生的三个观察点

1. **同一份数据可以被写成合格或不合格的论文**，差别在口径、符号、可复现信息；
2. **审稿意见必须能落到某个模块**（RESEARCH 补实验 / WRITING 改表述 / IDEA 改定位），否则 Revision 无法执行；
3. **达到轮次上限就停下**是对的：继续自动循环只会烧 token，不会自动提升质量。
