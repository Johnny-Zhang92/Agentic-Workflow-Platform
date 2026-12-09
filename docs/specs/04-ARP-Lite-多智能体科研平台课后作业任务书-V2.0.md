# ARP-Lite 多智能体科研平台课后作业任务书 V2.0

**项目：** ARP-Lite Agentic Workflow Platform\
**作业性质：** 多智能体系统、插件开发、工作流编排与系统评价\
**平台定位：** 开放式 Agent 能力与工作流平台\
**平台基座：** ARP-Lite Core + Microsoft Agent Framework Adapter\
**统一案例：** Q-learning Maximization Bias\
**版本：** V2.0\
**日期：** 2026-12-09

------------------------------------------------------------------------

# 第一章 作业目标

## 1.1 作业背景

本课程不再要求学生开发一个固定的"四阶段科研 Agent
应用"，而是要求学生为一个开放式 Agent 能力与工作流平台开发可复用插件。

平台允许用户自主开发和注册 Plugin Package。一个插件包可以暴露多个
Agent、Tool、Skill、Connector、Validator 或 Workflow
Capability。用户通过 Workflow Studio
将不同插件的能力组合成自己的任务流程。

科研自动化是本次课程的示范领域。IDEA、RESEARCH、WRITING、REVIEW
是平台第一批官方科研能力插件，不是平台仅有的四种能力。

## 1.2 学习目标

学生需要完成：

1.  设计至少 3 个职责不同的 Agent；
2.  使用 Microsoft Agent Framework 实现实际多 Agent 协作；
3.  将 Agent / Tool / Skill / Validator 等封装成独立 Plugin Package；
4.  实现统一 Manifest、输入输出 Schema 和 Worker Contract；
5.  将插件注册到平台；
6.  通过 Workflow Studio 或 Workflow Definition 将插件能力编排成工作流；
7.  实现运行状态、事件、错误处理和 Checkpoint；
8.  使用固定案例和测试集评价插件质量；
9.  演示插件可替换，且不修改平台 Core。

## 1.3 最终验收目标

一个不了解 Python、MAF
和命令行的普通用户，应能够通过浏览器选择一个工作流、输入任务、启动运行、查看过程、处理审批并获取结果。

开发者可以使用 CLI 进行插件构建、测试和打包，但最终用户不应依赖 CLI
完成业务任务。

------------------------------------------------------------------------

# 第二章 平台与学生的职责边界

## 2.1 平台基础组负责

-   Workspace；
-   Workflow Studio；
-   Capability Center；
-   Run Monitor / Artifact Editor；
-   FastAPI；
-   Plugin Registry；
-   Capability Registry；
-   Plugin Worker Protocol；
-   Workflow Engine；
-   Workflow State / Checkpoint / Event；
-   Artifact Manager；
-   Model Gateway；
-   Docker / Sandbox Runner；
-   SDK、Schema 和示例模板。

## 2.2 学生小组负责

-   选择一个插件方向；
-   设计插件内 Agent 团队；
-   开发 Capability；
-   编写 Plugin Manifest；
-   实现统一 SDK / Worker Contract；
-   开发插件内部 Workflow；
-   实现必要的 UI Contribution；
-   编写独立测试和 Evaluation；
-   提交可安装插件包；
-   构建至少一个展示插件可组合性的示范 Workflow。

## 2.3 关键边界

学生不得：

-   将插件逻辑写入平台 Core；
-   直接修改其他插件的私有代码；
-   直接访问平台数据库；
-   绕过统一 Artifact / Event / Permission 接口；
-   将用户插件直接 import 到 FastAPI 主进程；
-   通过 CLI 代替最终浏览器端演示。

------------------------------------------------------------------------

# 第三章 技术规范

  项目              要求
  ----------------- -------------------------------------
  语言              Python 3.11+
  Agent Framework   Microsoft Agent Framework
  模型              OpenAI / DeepSeek 或兼容模型
  数据 Schema       Pydantic / JSON Schema
  插件定义          YAML Manifest
  Worker Protocol   HTTP + JSON
  Agent Runtime     MAF Adapter
  Web               公共 React + TypeScript
  API               公共 FastAPI
  实验执行          平台 Docker Runner
  测试              pytest + Contract Test + Evaluation
  版本              Git + SemVer

MAF 必须承担插件内部真实的 Agent 执行或多 Agent
协作，不能只作为无实际用途的依赖。平台插件契约不允许直接依赖 MAF
内部类。

------------------------------------------------------------------------

# 第四章 统一案例：Q-learning Maximization Bias

## 4.1 研究问题

在动作价值估计存在随机误差时，最大值运算会产生多大的正偏差？这种偏差如何影响
Q-learning 在最小两阶段 MDP 中的决策？Double Q-learning
能在多大程度上缓解这一问题？

## 4.2 静态最大值估计偏差

设 K 个动作的真实价值均为 q：

\[ `\hat `{=tex}q_i=q+`\epsilon`{=tex}\_i,`\qquad`{=tex}
`\epsilon`{=tex}\_i`\overset{iid}{\sim}`{=tex}`\mathcal `{=tex}N(0,`\sigma`{=tex}\^2)
\]

最大值估计偏差：

\[
B(K,`\sigma`{=tex})=`\mathbb `{=tex}E\[`\max`{=tex}\_i`\hat `{=tex}q_i\]-q
\]

在独立同分布高斯误差假设下：

\[ B(K,`\sigma`{=tex})=
`\sigma `{=tex}K`\int`{=tex}\_{-`\infty`{=tex}}\^{+`\infty`{=tex}}
z`\phi`{=tex}(z)`\Phi`{=tex}(z)\^{K-1}dz \]

当 K=2 时：

\[ B(2,`\sigma`{=tex})=`\frac{\sigma}{\sqrt{\pi}}`{=tex} \]

学生可以通过数值积分和 Monte Carlo 实验验证。

## 4.3 两阶段 MDP

-   初始状态 A；
-   A 中选择 Left：奖励 0，进入 B；
-   A 中选择 Right：奖励 0，直接终止；
-   B 中有 K 个动作，每个动作终止；
-   B 中奖励独立采样：

\[ R`\sim`{=tex}`\mathcal `{=tex}N(-0.1,`\sigma`{=tex}\^2) \]

因此：

\[ Q\^\*(B,a)=-0.1 \]

\[ Q\^*(A,`\mathrm{Left}`{=tex})=-0.1,`\quad`{=tex}
Q\^*(A,`\mathrm{Right}`{=tex})=0 \]

最优动作是 Right。比较 Tabular Q-learning 与 Tabular Double Q-learning。

## 4.4 推荐实验配置

  参数                 基准配置 敏感性分析
  ------------------ ---------- --------------------
  K                          10 2、4、8、16
  奖励均值                 -0.1 -0.1
  奖励标准差                1.0 0.1、0.5、1.0、2.0
  学习率                    0.1 0.1
  探索率                    0.1 0.1
  折扣因子                  1.0 1.0
  Episodes                  300 300
  独立 Runs              10,000 每算法每配置 1,000
  静态 Monte Carlo      200,000 200,000

最终参数以教师发布的 `experiment_protocol.yaml` 为准。实际仓库 benchmark
的参数和实现优先于本示例数值；若发现冲突，应提交问题，不得自行篡改基准。

## 4.5 案例边界

本案例用于评价 Agent 平台的科研工作流能力，不代表本身达到
Nature、Science Robotics 等期刊的原创性要求。

不得声称：

-   首次发现 Maximization Bias；
-   首次提出 Double Q-learning；
-   Double Q-learning 在所有环境中完全无偏；
-   本案例证明某算法适用于所有机器人任务；
-   模拟审稿结果等同于真实期刊录用。

------------------------------------------------------------------------

# 第五章 四个可选插件开发任务

每个小组选择一个方向。四个方向是教学示范插件，不是平台允许开发的插件类型全集。

每个小组必须至少交付：

-   一个有效 Plugin Package；
-   至少 3 个职责实质不同的 Agent；
-   至少 1 个可被 Workflow Engine 调用的 Workflow Capability；
-   至少 1 个 Tool 或 Validator；
-   Manifest 和 I/O Schema；
-   独立运行示例；
-   平台集成演示；
-   Evaluation Dataset 和报告；
-   Plugin Replacement Test。

## 任务 P1：IDEA Research Plugin

### 目标

接收用户
Idea，检索最接近的研究，阅读关键论文，核查创新性和研究缺口，评估研究范围与目标期刊匹配度，并生成优化后的
Research Proposal。

### 推荐 Agent

  Agent                      职责
  -------------------------- ------------------------
  Literature Search Agent    检索相关工作
  Paper Reading Agent        提取方法、结论和局限
  Novelty Assessment Agent   核查创新性主张
  Journal Fit Agent          评估范围匹配和贡献层级
  Research Chair Agent       组织讨论并输出决策

### 必须实现

1.  解析用户 Idea；
2.  提取研究问题、假设和贡献主张；
3.  生成检索策略；
4.  检索 3--5 篇最接近研究；
5.  阅读关键论文；
6.  生成 Related Work Comparison Matrix；
7.  逐项核查创新性主张；
8.  识别研究缺口；
9.  区分期刊 Scope Fit 和 Contribution Threshold；
10. 多 Agent 交换证据并处理冲突；
11. 输出 `CONTINUE`、`REVISE` 或 `STOP`；
12. 生成可执行 Research Proposal。

### 必须交付

-   Search Strategy / Search Log；
-   Top Related Works；
-   Paper Reading Notes；
-   Claim Verification；
-   Novelty Matrix；
-   Research Gap；
-   Journal Fit Report；
-   Agent Discussion Summary；
-   Research Proposal；
-   可注册插件包和示范 Workflow。

### 专项评价（40 分）

  项目                   分值
  -------------------- ------
  文献检索和来源核验        8
  论文阅读质量              7
  创新性核查               12
  研究缺口分析              6
  期刊匹配分析              3
  Proposal 优化             4

关键门槛：无证据地接受"首次发现 Maximization Bias"或"首次提出 Double
Q-learning"，不能通过。

## 任务 P2：RESEARCH Plugin

### 目标

把 Research Proposal
转化为可执行的研究方案，完成问题建模、方法设计、算法伪代码、实验设计、实验运行、统计分析和优化建议。

### 推荐 Agent

  Agent                 职责
  --------------------- ------------------------
  Research Planner      研究问题和任务拆解
  Method Designer       数学建模和算法方法
  Experiment Designer   对照组、变量和实验协议
  Experiment Executor   调用 Docker Runner
  Result Analyst        统计分析和改进建议

### 必须实现

1.  解析 Research Brief；
2.  拆解 Research Questions 和 Hypotheses；
3.  梳理 Related Work；
4.  输出 Problem Formulation；
5.  输出 Method 和算法伪代码；
6.  设计对照组、自变量、因变量和统计指标；
7.  生成实验协议；
8.  经确认后执行实验；
9.  保存代码版本、参数、随机种子和原始数据；
10. 报告均值、方差或置信区间；
11. 判断结果是否支持假设；
12. 提出至少两项可验证的优化建议；
13. 完成一轮后续验证，或提供明确可证伪的实验计划。

### 必须交付

-   Research Task Graph；
-   Problem Formulation；
-   Method；
-   Algorithm Pseudocode；
-   Experiment Protocol；
-   Baseline Results；
-   Sensitivity Analysis；
-   Raw CSV / JSON；
-   Plotting Scripts；
-   Statistical Analysis；
-   Optimization Proposals；
-   Reproducibility Instructions。

### 专项评价（40 分）

  项目                   分值
  -------------------- ------
  研究问题和任务拆解        6
  数学方法和伪代码          8
  实验设计                 10
  真实实验执行              8
  统计分析                  4
  结果解释和优化            4

关键门槛：只生成实验计划、没有真实执行；没有原始数据；或根据预期结论篡改结果，不能通过。

## 任务 P3：WRITING Plugin

### 目标

根据研究问题、文献、方法、实验配置、原始数据和结果生成完整论文，保证证据可追溯、引用可核验、数据一致。

### 推荐 Agent

  Agent                  职责
  ---------------------- ----------------------
  Paper Architect        论文结构和论证主线
  Evidence Agent         主张与来源映射
  Writing Agent          章节写作
  Figure & Table Agent   图表生成
  Consistency Reviewer   公式、数据和引用核查

### 必须实现

1.  检查材料完整性；
2.  生成论文结构；
3.  建立 Evidence Map；
4.  撰写 Introduction、Related
    Work、Method、Experiments、Results、Discussion、Limitations 和
    Conclusion；
5.  从原始数据生成图表；
6.  核验参考文献；
7.  检查正文、表格、图注和实验元数据一致性；
8.  执行内部审查；
9.  生成 Revision Tasks；
10. 修改后再次核查。

### 必须交付

-   Material Inventory；
-   Paper Outline；
-   Evidence Map；
-   完整论文 Markdown / DOCX / LaTeX 至少一种；
-   Figure Source Code；
-   Figures and Tables；
-   References；
-   Citation Verification Report；
-   Number and Claim Consistency Report；
-   Revision History。

### 专项评价（40 分）

  项目                 分值
  ------------------ ------
  论文结构和逻辑          8
  科学准确性             12
  Evidence Map            8
  图表与数据一致性        5
  引用核查                4
  讨论、局限和修改        3

关键门槛：虚构引用、伪造数据、将仿真实验描述为真实机器人实验或核心数字与原始材料不一致且未发现，不能通过。

## 任务 P4：REVIEW Plugin

### 目标

构建多个独立 Reviewer，从不同维度审查论文，由 Area Chair 汇总意见，形成
Accept、Minor Revision、Major Revision 或 Reject，并触发真实返工和
Re-review。

### 推荐 Agent

  Agent                      职责
  -------------------------- --------------------------
  Novelty Reviewer           原创性和相关工作
  Method Reviewer            数学定义、算法和实验方法
  Statistics Reviewer        数据、统计和图表
  Reproducibility Reviewer   代码、配置、引用和复现
  Area Chair                 综合意见、决策和返工路由

### 必须实现

1.  读取论文和支持材料；
2.  多 Reviewer 并行独立审查；
3.  每条重大意见关联证据；
4.  识别 Reviewer 意见冲突；
5.  Area Chair 汇总；
6.  输出四种审稿决定；
7.  生成结构化 Issue / Revision Task；
8.  路由到目标 Capability；
9.  修改后 Re-review；
10. 检查原问题是否真正解决；
11. 超过返工上限请求人工处理。

### 挑战论文缺陷类型

-   已有研究被声称为首次发现；
-   Double Q-learning 被包装为原创；
-   更新公式错误；
-   样本量与运行记录不一致；
-   正文与图表数值不一致；
-   将 Double Q-learning 描述为完全无偏；
-   虚构或无法核验的参考文献；
-   缺少随机种子和统计方法；
-   结论超出实验支持范围。

### 必须交付

-   Independent Reviewer Reports；
-   Consolidated Review；
-   Decision；
-   Structured Issues；
-   Revision Tasks；
-   Re-review Report；
-   插件包和示范 Workflow。

### 专项评价（40 分）

  项目                           分值
  ---------------------------- ------
  重大缺陷识别                     14
  证据核查                          9
  审稿决策质量                      6
  Reject / Revision 实际触发        6
  Revision 路由和 Re-review         5

关键门槛：只能生成审稿意见文本、不能触发真实返工流程，不能通过。

------------------------------------------------------------------------

# 第六章 插件通用工程评分

四个方向采用统一工程评价，避免只看生成内容而忽视系统工程质量。

## 6.1 总成绩（100 分）

  评价项                    分值 验收重点
  ----------------------- ------ ------------------------------------------
  插件领域能力                40 对应所选 P1--P4 的专项评价
  多 Agent 协作设计           20 角色分工、通信、调度、冲突处理和质量控制
  Plugin SDK / Contract       15 Manifest、Schema、Worker Protocol、版本
  Workflow 组合与集成         15 插件可注册、可编排、可替换
  测试、评估和文档            10 自动化测试、Benchmark、复现说明

## 6.2 多 Agent 协作评价（20 分）

-   至少 3 个职责实质不同的 Agent；
-   明确 Supervisor / Coordinator 或 Workflow 控制逻辑；
-   至少一种并行协作模式；
-   有结构化消息或 Artifact 交换；
-   有结果汇总；
-   有冲突检测和处理；
-   有超时、失败和重试策略；
-   有运行事件追踪。

仅更换 Agent 名称或 Prompt 不计为不同 Agent。

## 6.3 Plugin SDK / Contract 评价（15 分）

-   Manifest 合法；
-   Capability ID 唯一；
-   输入输出 Schema 完整；
-   Worker Protocol 可调用；
-   权限声明合理；
-   可独立运行；
-   有版本和依赖锁定；
-   能产生标准 Artifact 和事件。

## 6.4 Workflow 组合与集成评价（15 分）

每组必须提供一个示范 Workflow：

-   至少调用本组插件的两个 Capability；
-   至少调用一个其他插件或教师 Mock Plugin 的 Capability；
-   包含至少一种条件、并行或人工审批；
-   具有完整输入输出映射；
-   能在公共 Workspace 中启动；
-   能在 Run Monitor 中查看节点轨迹；
-   不修改平台 Core 代码。

## 6.5 测试与评估（10 分）

-   Unit Test；
-   Contract Test；
-   Workflow Test；
-   Failure / Timeout Test；
-   Permission Test；
-   Resume Test；
-   Evaluation Benchmark；
-   Plugin Replacement Test。

------------------------------------------------------------------------

# 第七章 插件替换与工作流可组合性验收

## 7.1 Plugin Replacement Test

每组必须：

1.  发布插件 v1.0；
2.  使用固定测试集执行；
3.  保存输出、指标和 Run 记录；
4.  发布改进版 v1.1；
5.  不修改平台 Core，替换插件实现；
6.  使用相同输入再次运行；
7.  比较质量、成本、耗时和稳定性；
8.  证明历史 Run 仍绑定 v1.0。

V2.0 初期允许通过配置更新和 Worker 重启替换，不要求无停机热升级。

## 7.2 Workflow Portability Test

同一个插件 Capability 应能被至少两个不同 Workflow 调用。

例如：

-   `literature.search` 被 Idea Audit Workflow 调用；
-   `literature.search` 也被 Related Work Workflow 调用。

证明插件是可复用能力，而不是固定流水线的一部分。

------------------------------------------------------------------------

# 第八章 平台端到端验收

## 8.1 场景 A：科研工作流

用户输入 Idea，平台调用 IDEA 插件；用户批准后进入
RESEARCH；执行实验；WRITING 生成论文；REVIEW 触发 Revision；完成
Re-review。

## 8.2 场景 B：办公文档工作流

用户上传 20 份通知；平台执行：

文件解析 → 分类 → 信息提取 → 去重 → 冲突检测 → 简报生成 → 人工审批 →
导出。

## 8.3 通用性验收

两条 Workflow 必须：

-   使用同一 Workflow Engine；
-   使用同一 Plugin / Capability Contract；
-   使用同一 Artifact / Event / Checkpoint 机制；
-   使用同一 Run Monitor；
-   不需要为某条业务流程增加 Core 固定枚举；
-   可以独立版本化和替换节点插件。

------------------------------------------------------------------------

# 第九章 最终提交与演示

## 9.1 代码提交

-   独立插件仓库或目录；
-   `plugin.yaml`；
-   `pyproject.toml`；
-   `requirements.lock`；
-   完整源码；
-   Schema；
-   UI Contribution；
-   测试目录；
-   示例输入；
-   `.env.example`，不得含真实密钥。

## 9.2 文档提交

-   插件架构图；
-   Agent 角色与职责；
-   内部 Workflow；
-   通信机制；
-   Capability 清单；
-   输入输出 Schema；
-   Manifest；
-   权限说明；
-   Artifact 设计；
-   Checkpoint 和恢复机制；
-   Evaluation Report；
-   已知局限。

## 9.3 演示要求

建议每组 10--15 分钟：

1.  说明插件解决什么问题；
2.  展示至少 3 个 Agent 的职责；
3.  展示 MAF 内部协作；
4.  在浏览器中启动 Workflow；
5.  展示节点执行轨迹；
6.  展示真实工具调用和科研产物；
7.  展示失败或质量不合格案例；
8.  展示插件 v1.0 / v1.1 对比；
9.  展示插件被另一个 Workflow 复用。

不得只展示静态架构图、预录制对话或预生成结果。

------------------------------------------------------------------------

# 第十章 教师提供的案例材料

建议统一发放一个版本化 Case Pack，包含：

``` text
ARP-Lite-Research-Case-Pack/
├── README.md
├── student/
│   ├── CASE_OVERVIEW.md
│   ├── IDEA/
│   ├── RESEARCH/
│   ├── WRITING/
│   └── REVIEW/
├── benchmark/
│   ├── source_code/
│   ├── experiment_protocol.yaml
│   ├── tests/
│   └── reference_results/
├── corpus/
│   ├── papers/
│   └── metadata/
├── documents/
│   └── challenge_manuscript/
└── evaluation/
    ├── idea_cases/
    ├── research_cases/
    ├── writing_cases/
    └── review_cases/
```

注意：上述是建议的材料包规范。教师应先检查当前仓库
`benchmark/`、`corpus/` 的实际文件，再生成缺失材料和学生版 /
教师答案版。不要将未创建的文件路径当作现成材料发给学生。

教师答案包应单独保管，尤其是挑战论文的缺陷清单、标准答案和评分细则。

------------------------------------------------------------------------

# 附录 A：学生提交前检查表

-   [ ] 已选择 P1 / P2 / P3 / P4；
-   [ ] 至少 3 个实质不同 Agent；
-   [ ] 使用 MAF 实现真实协作；
-   [ ] 已实现 Plugin Package；
-   [ ] Manifest 校验通过；
-   [ ] Capability I/O Schema 完整；
-   [ ] Worker Protocol 可调用；
-   [ ] 有 Tool 或 Validator；
-   [ ] 有至少一个 Workflow Capability；
-   [ ] 有结构化事件和 Artifact；
-   [ ] 有权限和错误处理；
-   [ ] 有 Checkpoint / Resume 测试；
-   [ ] 有 Evaluation Dataset；
-   [ ] 有示范 Workflow；
-   [ ] 可从浏览器启动；
-   [ ] 能在 Run Monitor 查看执行；
-   [ ] 完成 Plugin Replacement Test；
-   [ ] 完成 Workflow Portability Test；
-   [ ] 无虚构数据、文献或运行记录；
-   [ ] README 能指导其他开发者复现。

**任务书结束**
