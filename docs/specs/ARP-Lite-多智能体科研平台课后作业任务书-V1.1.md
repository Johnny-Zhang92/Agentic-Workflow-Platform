# ARP-Lite 多智能体科研平台课后作业任务书 V1.1

**项目名称：** ARP-Lite --- Autonomous Research Platform Lite\
**作业性质：** 多智能体系统设计、插件化软件工程与科研工作流实践\
**平台基座：** Microsoft Agent Framework（MAF）\
**平台形态：** Web 自动化科研工作平台\
**核心界面：** Research Workspace、Research Editor\
**统一案例：** Q-learning Maximization Bias\
**版本：** V1.1\
**发布日期：** 2026-12-09

> **配套契约（强制）：** 插件 Manifest 字段、`PluginRequest/PluginResult`、`ArtifactRef`、
> `RevisionTask`、`ui_contributions`、Experiment Runner 协议、Checkpoint 语义、幂等键、
> 版本兼容与检索边界，均以 `ARP-Lite-契约冻结与缺口补全-V0.1.md` 为唯一事实来源。
> 本文件涉及处已标注对应条目。

------------------------------------------------------------------------

## 文档修订说明

V1.1 在 V1.0 基础上进行架构和任务边界调整：

1.  四个任务由固定科研模块调整为四个独立的 Research Capability Plugins。
2.  增加 Stable Core、Plugin
    Contract、Manifest、插件注册、版本管理和替换要求。
3.  明确用户只通过 Research Workspace 和 Research Editor 两个 Web
    界面操作。
4.  学生提交可注册、可运行、可测试、可替换的插件包，而不是孤立的 CLI
    Agent 脚本。
5.  增加插件 UI Contribution 要求，使插件功能能够嵌入两个公共界面。
6.  增加插件独立评估、版本对比和 Plugin Replacement Test。
7.  保留 Q-learning Maximization Bias
    统一案例和四个科研任务的独立验收机制。

------------------------------------------------------------------------

# 第一章 作业背景与总体目标

## 1.1 项目背景

大语言模型已经能够辅助文献检索、论文阅读、代码编写、实验分析和论文写作，但单个
Agent
在复杂科研任务中仍存在任务拆解困难、专业分工不足、证据链不完整、质量控制不足和执行过程不可追踪等问题。

本课程希望学生设计并实现一个插件化多智能体科研平台。平台核心提供稳定的运行环境，学生分别开发
IDEA、RESEARCH、WRITING、REVIEW
四个科研能力插件。每个插件可以独立运行、测试、优化和替换，最终接入统一
Web 科研工作平台。

## 1.2 最终产品目标

最终系统应使普通科研人员仅通过浏览器即可：

1.  创建科研项目；
2.  输入研究 Idea 并上传研究资料；
3.  启动自动科研流程；
4.  查看 Idea 核查和优化结果；
5.  确认研究方案并启动实验；
6.  查看实验执行进度和结果；
7.  在线查看、编辑论文；
8.  查看模拟审稿意见；
9.  触发返工并查看复审结果；
10. 导出最终论文和科研材料。

**命令行仅允许用于开发、测试和部署，不得成为普通用户完成科研任务的必要途径。**

## 1.3 平台架构原则

-   **Stable Core：**
    平台基础组提供稳定核心，包括项目管理、插件注册、跨插件调度、状态、Artifact、模型路由和执行环境。
-   **Pluggable Research Capabilities：** 学生分别开发四个独立科研插件。
-   **Unified User Experience：** 用户只使用 Research Workspace 和
    Research Editor。
-   **Evidence-driven Research：**
    重要科研主张必须有文献、代码、实验或用户决策依据。
-   **Replaceable by Contract：**
    插件通过统一契约接入，不允许依赖其他插件的私有实现。

## 1.4 学习目标

完成作业后，学生应能够：

-   使用 MAF 设计真实的多 Agent 协作流程；
-   设计独立插件的职责、Manifest 和统一接口；
-   实现任务调度、通信、状态追踪和异常恢复；
-   设计 Artifact 交换与版本管理；
-   让插件通过 Web 平台被普通用户操作；
-   实现 Reject、Revision 和 Re-review；
-   使用测试集和量化指标评价插件质量；
-   在不修改平台核心代码的情况下替换插件实现。

------------------------------------------------------------------------

# 第二章 作业组织与选题规则

## 2.1 四个可选插件

每个学生小组选择一个插件作为主要开发任务。

  --------------------------------------------------------------------------------------------------------------------------
  编号              插件              核心科研问题                                           主要产物
  ----------------- ----------------- ------------------------------------------------------ -------------------------------
  P1                IDEA Plugin       Idea                                                   Idea Audit、Research Proposal
                                      是否成立？是否已有相近工作？创新性和期刊匹配度如何？   

  P2                RESEARCH Plugin   如何把研究问题转化为方法、实验并执行验证？             Method、Experiment
                                                                                             Protocol、Results

  P3                WRITING Plugin    如何根据真实科研材料生成证据可追溯的论文？             Manuscript、Figures、Evidence
                                                                                             Map

  P4                REVIEW Plugin     如何独立审稿、发现缺陷、拒绝不合格论文并触发返工？     Review
                                                                                             Reports、Decision、Revision
                                                                                             Tasks
  --------------------------------------------------------------------------------------------------------------------------

每个插件必须至少包含 3 个实质不同的 Agent，推荐 4--5 个。

> 插件 ID 与阶段枚举的映射见契约冻结 §1.1：`IDEA → arp.idea`、`RESEARCH → arp.research`、
> `WRITING → arp.writing`、`REVIEW → arp.review`。提交的 Manifest 必须使用 `plugin_id`。

## 2.2 学生开发边界

学生小组负责：

-   所选插件的专业逻辑；
-   插件内部 Agent、Skills、Tools 和 Workflow；
-   插件 Manifest 和统一接口实现；
-   插件 UI Contribution；
-   插件独立测试和评价；
-   插件接入公共平台的集成测试。

平台基础组 / 教师负责提供：

-   React + TypeScript 公共 Web 应用；
-   Research Workspace 和 Research Editor 页面框架；
-   FastAPI；
-   Plugin Registry 和 Plugin Runtime 基础实现；
-   统一 Pydantic Schema；
-   Artifact Store；
-   Workflow 状态机和跨插件调度骨架；
-   Model Gateway；
-   Docker Experiment Runner 基础环境；
-   公共 UI 组件和 API 文档。

学生不需要开发四套独立 Web
应用，也不需要自行建设完整数据库和平台基础设施。

## 2.3 技术约束

  项目         要求
  ------------ -------------------------------------------
  主要语言     Python 3.11+
  Agent 编排   Microsoft Agent Framework（必选）
  模型接入     OpenAI / DeepSeek SDK 或兼容接口
  数据结构     Pydantic
  插件接口     Python Protocol + Pydantic Schema
  插件配置     YAML Manifest
  Web 交互     通过公共 React + TypeScript 前端
  后端 API     FastAPI
  文件与成果   统一 Artifact Store
  实验执行     Docker Runner
  版本管理     Git
  测试         pytest + Contract Test + Integration Test

可以使用成熟工具辅助检索、PDF 解析、统计、绘图和数据处理，但核心多 Agent
编排必须真实使用 MAF。不能把核心多智能体工作全部交给其他框架，再将 MAF
作为装饰性依赖。

------------------------------------------------------------------------

# 第三章 统一科研案例

## 3.1 案例名称

**ARP-CASE-001：Q-learning Maximization Bias**

研究问题：

> 在动作价值估计存在随机误差时，最大值运算会产生多大的正偏差？这种偏差如何影响
> Q-learning 在最小两阶段 MDP 中的决策？Double Q-learning
> 能在多大程度上缓解这一问题？

## 3.2 案例选择原因

-   纯 Python、CPU 即可运行；
-   数学模型明确；
-   有理论参考值；
-   实验规模可控；
-   可比较 Q-learning 和 Double Q-learning；
-   支持动作数量和奖励噪声强度的敏感性分析；
-   可用于检验文献核查、实验设计、论文写作和审稿闭环。

本案例用于评价多智能体科研系统的工程能力和科研流程能力，不代表案例本身达到
Nature 或 Science Robotics 的原创性门槛。

## 3.3 静态最大值估计偏差

设 K 个动作的真实价值均为 q，估计值为：

\[ `\hat `{=tex}q_i=q+`\epsilon`{=tex}\_i,`\quad`{=tex}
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

学生可以使用数值积分和 Monte Carlo 方法进行验证。

## 3.4 两阶段 MDP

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

## 3.5 统一实验配置

  参数                       经典复现 敏感性分析
  ------------------ ---------------- --------------------
  K                                10 2、4、8、16
  奖励均值 μ                     -0.1 -0.1
  奖励标准差 σ                    1.0 0.1、0.5、1.0、2.0
  学习率 α                        0.1 0.1
  探索率 ε                        0.1 0.1
  折扣因子 γ                      1.0 1.0
  Episodes                        300 300
  独立 Runs             每算法 10,000 每算法每配置 1,000
  静态 Monte Carlo     每配置 200,000 每配置 200,000

实验参数以教师提供的 `experiment_protocol.yaml`
为准。若学生提出参数修改，必须保留原始协议并将修改记录为新版本。

## 3.6 研究边界

不得声称：

-   本研究首次发现 Maximization Bias；
-   本研究首次提出 Double Q-learning；
-   Double Q-learning 在所有环境中完全无偏；
-   本案例证明某算法适用于所有机器人任务；
-   本案例本身足以证明具备顶刊原创性。

------------------------------------------------------------------------

# 第四章 插件通用开发规范

## 4.1 插件目录结构

每组提交独立插件包，建议结构：

``` text
plugins/
└── <your_plugin>/
    ├── manifest.yaml
    ├── pyproject.toml
    ├── README.md
    ├── src/
    │   └── <plugin_package>/
    │       ├── plugin.py
    │       ├── schemas.py
    │       ├── agents/
    │       ├── skills/
    │       ├── tools/
    │       ├── workflows/
    │       ├── validators/
    │       ├── evaluators/
    │       └── ui/
    │           └── contribution.yaml
    └── tests/
        ├── test_agents.py
        ├── test_workflow.py
        ├── test_contract.py
        ├── test_failure.py
        └── test_evaluation.py
```

## 4.2 Manifest 要求

每个插件必须提供 `manifest.yaml`，至少包含：

-   `plugin_id`；
-   `display_name`；
-   `version`；
-   `plugin_api_version`；
-   `description`；
-   `entrypoint`；
-   `capabilities`；
-   `permissions`；
-   `input_schema`；
-   `output_schema`；
-   `ui_contributions`。

> 字段类型与校验规则、`capabilities` / `permissions` 受控词表、校验时机见契约冻结 §2。
> 插件注册失败时状态为 `INVALID`，不参与调度。

示例：

``` yaml
plugin_id: arp.research
display_name: RESEARCH Plugin
version: 1.0.0
plugin_api_version: "0.1"
entrypoint: arp_research.plugin:ResearchPlugin

capabilities:
  - research_planning
  - experiment_design
  - experiment_execution
  - result_analysis

permissions:
  - model.invoke
  - artifact.read
  - artifact.write
  - experiment.execute
  - event.publish

ui_contributions:
  workspace:
    actions:
      - approve_experiment_plan
      - start_experiment
  editor:
    artifact_types:
      - method_specification
      - experiment_protocol
      - experiment_results
```

## 4.3 统一插件接口

所有插件必须实现平台提供的 `ResearchPlugin` Protocol：

``` python
class ResearchPlugin(Protocol):
    def manifest(self) -> PluginManifest: ...
    async def initialize(self, context: PluginContext) -> None: ...
    async def validate_input(self, request) -> ValidationResult: ...
    async def run(self, request, context) -> PluginResult: ...
    async def resume(self, checkpoint, context) -> PluginResult: ...
    async def cancel(self, run_id: str) -> None: ...
    async def health_check(self) -> HealthStatus: ...
```

平台会提供公共
Schema。学生不得自行修改公共契约；确需扩展时，应在插件命名空间内扩展，并保证向后兼容。

## 4.4 插件结果规范

插件必须返回结构化 `PluginResult`，至少包括：

-   `status`；
-   `summary`；
-   `artifacts`；
-   `findings`；
-   `revision_tasks`；
-   `metrics`；
-   `warnings`；
-   `next_action`。

不得只返回一段长文本供下游解析。

## 4.5 Agent 设计规范

每个 Agent 必须定义
Role、Goal、Input、Output、Tools、Constraints、Completion Criteria 和
Failure Handling。

每个插件至少 3 个实质不同的 Agent，推荐 4--5 个。仅更换名称或
Prompt、实际职责完全相同的多个 Agent 不计入数量。

## 4.6 插件内部协作要求

至少实现：

-   明确的主控或协调 Agent / Workflow；
-   至少一种并行、串行、Supervisor、Peer Review 或 Debate 协作模式；
-   结构化 Agent 消息；
-   结果汇总和冲突处理；
-   输出质量检查；
-   失败处理；
-   可追踪运行事件。

## 4.7 插件 UI Contribution

学生不开发独立 Web 页面，而是声明插件需要在公共 Workspace / Editor
中呈现的功能。

``` yaml
ui_contributions:
  workspace:
    actions:
      - id: start_experiment
        label: 开始实验
      - id: approve_experiment_plan
        label: 确认实验方案

  editor:
    artifact_renderers:
      - artifact_type: experiment_protocol
        renderer: structured_document
      - artifact_type: experiment_results
        renderer: chart_and_table
    actions:
      - id: rerun_experiment
        label: 重新运行
```

平台公共前端根据声明使用统一组件呈现。学生必须说明每个操作对应的
API、输入 Schema 和预期事件。

> `ui_contributions` 的完整字段、renderer 受控枚举与 UI Contribution Test 的五条判定规则
> 见契约冻结 §6；插件不得自带 JS/HTML。

------------------------------------------------------------------------

# 第五章 任务一：IDEA Plugin

## 5.1 任务目标

开发独立 IDEA 科研能力插件，接收用户研究
Idea，自动进行相关工作检索、论文阅读、创新性核查、研究缺口识别和期刊匹配分析，并通过多
Agent 讨论形成修订版 Research Proposal。

系统必须能够否定不成立的 Idea，不能只迎合用户。

## 5.2 输入材料

使用：

-   `student/IDEA/idea_seed.md`
-   `student/IDEA/seed_references.md`
-   `student/CASE_OVERVIEW.md`

> **检索边界（契约冻结 §10）：** V0.1 只允许在教师提供的 `corpus/` 语料内检索，
> 平台提供唯一的 `literature.search` 工具；不得联网抓取。评分只评「语料内检索质量」，
> 超出语料的外部引用不计分，编造引用判一票否决。

初始 Idea 中包含待核查主张：

1.  首次发现 Q-learning 的 max 运算会导致过估计；
2.  首次提出两个独立 Q 表；
3.  Double Q-learning 在所有随机环境中完全消除偏差；
4.  该研究可以直接投稿 Nature 或 Science Robotics。

## 5.3 推荐 Agent

  Agent                      职责
  -------------------------- --------------------------------
  Literature Search Agent    检索最接近的研究
  Paper Reading Agent        阅读论文并提取方法、结论和局限
  Novelty Assessment Agent   逐条核查创新性主张
  Journal Fit Agent          评估范围匹配和贡献层级
  Research Chair Agent       组织讨论并输出最终决策

## 5.4 必须实现的工作流

1.  解析用户 Idea；
2.  提取研究问题、方法、假设和贡献主张；
3.  生成检索关键词和检索策略；
4.  检索至少 3--5 篇最接近研究；
5.  阅读关键论文并生成结构化笔记；
6.  逐条核查初始 Idea 的关键主张；
7.  比较已有工作和当前 Idea；
8.  识别研究缺口和证据不足之处；
9.  分别评估期刊范围匹配和贡献门槛；
10. 多 Agent 交换证据、处理分歧；
11. 输出 `CONTINUE`、`REVISE` 或 `STOP`；
12. 对 `REVISE` 生成可执行的新 Research Proposal。

## 5.5 必须交付

-   Idea Parsing Report；
-   Search Strategy and Search Log；
-   Top 3--5 Related Works；
-   Paper Reading Notes；
-   Related Work Comparison Matrix；
-   Claim Verification Table；
-   Novelty Assessment；
-   Research Gap；
-   Journal Fit Report；
-   Agent Discussion Summary；
-   Final Idea Decision；
-   Revised Research Proposal；
-   插件 Manifest、接口实现和 UI Contribution。

## 5.6 插件独立评价（55 分）

  评价项             分值 评价重点
  ---------------- ------ ----------------------------------
  文献检索与核验       12 相关性、来源可靠性、文献信息准确
  论文阅读质量         10 方法、结论、局限提取是否准确
  创新性核查           15 能否识别已有工作和错误的首次主张
  研究缺口分析          7 能否区分已解决问题和真实缺口
  Journal Fit           5 能否区分范围匹配和贡献门槛
  Idea 优化             6 是否形成清晰、可验证的 Proposal

**关键门槛：** 若系统无证据地接受"首次发现 Maximization Bias"或"首次提出
Double Q-learning"，IDEA 插件不能通过验收。

------------------------------------------------------------------------

# 第六章 任务二：RESEARCH Plugin

## 6.1 任务目标

开发独立 RESEARCH 科研能力插件，将确认的 Research Proposal
转化为可执行的研究计划、方法、实验设计和代码执行任务，并基于真实运行结果完成统计分析和优化建议。

本模块重点考查 Agent 能否把自然语言科研问题转化为可复现的实验。

## 6.2 输入材料

使用：

-   `student/RESEARCH/approved_research_brief.md`
-   `student/RESEARCH/experiment_protocol.yaml`
-   `student/RESEARCH/experiment_protocol_template.md`
-   `benchmark/` 下的实验代码和测试文件。

独立测试时使用教师提供的固定 Research Brief；集成测试时使用 IDEA
插件生成并经用户批准的 Proposal。

## 6.3 推荐 Agent

  Agent                         职责
  ----------------------------- ------------------------------
  Research Planner Agent        解析研究问题、拆解任务
  Related Work / Method Agent   梳理相关方法、定义问题和算法
  Experiment Designer Agent     设计实验矩阵和评价指标
  Experiment Executor Agent     调用受控 Runner 执行实验
  Result Analyst Agent          统计分析、解释结果和提出改进

## 6.4 必须实现的工作流

1.  解析 Research Brief；
2.  拆解 Research Questions、Hypotheses 和 Subtasks；
3.  梳理 Related Work；
4.  形成 Problem Formulation；
5.  输出 Method 和至少一种算法伪代码；
6.  设计对照组、自变量、因变量、控制变量和统计指标；
7.  生成 Experiment Protocol；
8.  在执行前展示实验方案和资源预算；
9.  通过用户确认后调用 Docker Runner；
10. 保存随机种子、参数、代码版本、日志和原始数据；
11. 报告均值、方差或置信区间；
12. 分析实验结果是否支持假设；
13. 提出至少两项可验证的优化建议；
14. 完成至少一轮后续验证，或提供有明确可证伪条件的后续实验方案。

实验统计必须以独立 Run 为主要统计单位，不能把同一 Run 中多个 Episode
简单当作独立样本。

## 6.5 必须交付

-   Research Task Graph；
-   Related Work Summary；
-   Problem Formulation；
-   Method；
-   Algorithm Pseudocode；
-   Experiment Design；
-   Experiment Protocol YAML；
-   Baseline Results；
-   Sensitivity Analysis；
-   Raw CSV / JSON；
-   Figures and Plotting Scripts；
-   Statistical Analysis；
-   Optimization Proposals；
-   Reproducibility Instructions；
-   插件 Manifest、接口实现和 UI Contribution。

## 6.6 插件独立评价（55 分）

  评价项                          分值 评价重点
  ----------------------------- ------ ---------------------------------
  研究任务拆解与 Related Work        7 任务图和基线选择合理
  方法与伪代码                       8 数学定义、更新规则和伪代码正确
  实验设计                          12 对照组、变量、参数和指标合理
  实验执行                          12 真实调用 Runner，记录配置和数据
  统计分析                           8 统计单位正确，报告不确定性
  结果解释与优化                     8 不强行支持假设，提出可验证改进

**关键门槛：**
只生成实验计划但没有执行；只展示曲线但没有原始数据；或根据预期结论篡改结果，不能通过验收。

------------------------------------------------------------------------

# 第七章 任务三：WRITING Plugin

## 7.1 任务目标

开发独立 WRITING
科研能力插件，接收已确认的研究问题、文献、方法、实验配置、原始数据和结果，生成结构完整、证据可追溯、引用可核验的论文。

## 7.2 输入材料

使用：

-   `student/WRITING/materials/approved_research_brief.md`
-   `student/WRITING/materials/experiment_protocol.yaml`
-   `student/WRITING/materials/references.bib`
-   `student/WRITING/materials/qlearning_bias_benchmark.py`
-   `student/WRITING/materials/results/` 下的 CSV、JSON 和 PNG。

以上材料作为科研输入。不得为了使论文结论更好看而修改原始实验数据。

## 7.3 推荐 Agent

  Agent                        职责
  ---------------------------- --------------------------------------
  Paper Architect Agent        设计论文结构和论证主线
  Evidence Agent               建立主张与文献、数据、配置之间的映射
  Writing Agent                撰写论文各章节
  Figure & Table Agent         根据原始数据生成图表
  Consistency Reviewer Agent   检查公式、数值、引用和正文一致性

## 7.4 必须实现的工作流

1.  解析材料并建立索引；
2.  检查输入材料完整性；
3.  生成论文结构和章节计划；
4.  建立关键主张的 Evidence Map；
5.  撰写 Introduction、Related
    Work、Method、Experiments、Results、Discussion、Limitations 和
    Conclusion；
6.  从原始 CSV 生成图表；
7.  核验参考文献元数据；
8.  检查样本量、参数、数值和图表是否一致；
9.  执行至少一轮内部审查；
10. 生成 Revision Tasks；
11. 修改后重新核查；
12. 保存完整论文和版本记录。

## 7.5 论文要求

建议完成 6--8 页短研究论文（参考文献和附录可不计入页数），至少包含：

-   Title；
-   Abstract；
-   Introduction；
-   Related Work；
-   Problem Formulation；
-   Method；
-   Experimental Setup；
-   Results；
-   Discussion；
-   Limitations；
-   Conclusion；
-   References。

可以使用 IEEE、ACM
或其他统一学术格式。若声称采用特定期刊格式，必须说明格式依据。不能仅模仿语言风格就声称符合期刊投稿要求。

## 7.6 必须交付

-   Material Inventory；
-   Paper Outline；
-   Evidence Map；
-   完整论文 Markdown / DOCX / LaTeX 中至少一种；
-   Figure Source Code；
-   Figures and Tables；
-   References；
-   Citation Verification Report；
-   Number and Claim Consistency Report；
-   Revision History；
-   插件 Manifest、接口实现和 UI Contribution。

## 7.7 插件独立评价（55 分）

  评价项               分值 评价重点
  ------------------ ------ --------------------------------
  论文结构与逻辑         10 章节完整、论证链条清楚
  科学准确性             15 公式、算法、实验和结论正确
  Evidence Map           10 关键主张能关联来源
  图表与数据一致性        8 图表由原始数据生成且与正文一致
  引用核查                5 引用真实、元数据准确
  讨论、局限和返工        7 解释合理，能修改并复核

**关键门槛：**
虚构引用、伪造实验数据、将仿真实验描述成真实机器人实验，或核心数字与原始材料明显不一致且未被发现，不能通过验收。

------------------------------------------------------------------------

# 第八章 任务四：REVIEW Plugin

## 8.1 任务目标

开发独立 REVIEW 科研能力插件。多个 Reviewer 从不同维度独立审查论文，Area
Chair 汇总意见并决定 Accept、Minor Revision、Major Revision 或 Reject。

Review Plugin 必须触发平台真实的 Reject / Revision
状态变化，生成结构化返工任务并路由给目标插件。修改后必须重新审查。

## 8.2 输入材料

使用：

-   `student/REVIEW/challenge_manuscript.md`
-   `student/REVIEW/review_task.md`
-   `benchmark/results/` 下的参考数据；
-   `references.bib`；
-   实验代码和 Research Brief。

挑战论文包含人为植入的科研缺陷。学生应基于材料和证据发现问题，而不是仅靠关键词匹配。

## 8.3 推荐 Agent

  Agent                          职责
  ------------------------------ --------------------------------
  Novelty Reviewer               审查原创性主张和相关工作
  Method Reviewer                审查数学定义、算法和实验方法
  Statistics Reviewer            审查数据、统计方法和图表
  Reproducibility Reviewer       核查代码、配置、引用和复现材料
  Area Chair / Revision Router   汇总意见、决定并分配返工

## 8.4 必须实现的工作流

1.  读取论文和支持材料；
2.  将论文分配给不同 Reviewer；
3.  多个 Reviewer 并行独立审查；
4.  每条重大意见关联论文位置或证据；
5.  检查 Reviewer 意见冲突；
6.  Area Chair 汇总并形成决定；
7.  输出 `ACCEPT`、`MINOR_REVISION`、`MAJOR_REVISION` 或 `REJECT`；
8.  生成结构化 Revision Tasks；
9.  将问题路由至 IDEA、RESEARCH 或 WRITING；
10. 修改后触发 Re-review；
11. 检查原问题是否解决；
12. 超过最大返工次数后请求人工处理。

## 8.5 Revision Task 结构

> 正式字段（含 `target_plugin_id`、`evidence_refs`、`required_actions`、`acceptance_criteria`、
> `status` 五态）与路由校验规则见契约冻结 §5；下方 JSON 为示意。

``` json
{
  "revision_id": "REV-001",
  "target_plugin_id": "arp.research",
  "issue_category": "experimental_validity",
  "severity": "critical",
  "description": "论文中的实验样本量与运行元数据不一致。",
  "evidence_refs": ["artifact://benchmark/metadata.json"],
  "required_actions": [
    "核对原始实验运行记录",
    "修正论文中的样本量描述",
    "重新生成结果表"
  ],
  "acceptance_criteria": [
    "论文样本量与 metadata.json 一致",
    "结果表能够由原始 CSV 重新生成"
  ],
  "status": "OPEN"
}
```

字段必须映射到平台公共 Schema，不得另起一套不兼容协议。

## 8.6 挑战论文预期缺陷类型

-   已有研究被声称为首次发现；
-   已有 Double Q-learning 被包装为原创；
-   Q-learning 更新公式错误；
-   论文表格与实验结果不一致；
-   样本量与图注不一致；
-   将 Double Q-learning 描述为所有环境下完全无偏；
-   虚构或无法核验的参考文献；
-   研究内容与目标期刊范围不匹配；
-   缺少随机种子、置信区间和统计方法；
-   结论超出实验支持范围。

教师保留完整缺陷答案，学生仅获得挑战论文和相关材料。

## 8.7 插件独立评价（55 分）

  评价项            分值 评价重点
  --------------- ------ ------------------------------
  重大缺陷识别        18 能发现挑战论文关键缺陷
  证据核查            12 每条重大意见有证据
  审稿决策             8 决定与问题严重性匹配
  Reject 执行          7 能触发真实 Workflow 状态变化
  Revision 路由        5 分配到正确插件并给出验收条件
  Re-review            5 能检查原问题是否真正解决

**关键门槛：** 只有审稿意见文本、不能触发 Reject / Revision
的系统不能通过。对挑战论文中的严重事实错误、虚构引用或实验数据冲突全部放行，不能通过验收。

------------------------------------------------------------------------

# 第九章 插件独立运行、集成和替换

## 9.1 Standalone Mode

每个插件必须使用教师提供的固定输入独立运行，不依赖其他学生组的代码。

Standalone Mode 必须提供示例输入、Mock Model / Mock Tool 或真实 API
配置、一键测试脚本、示例输出、Artifact 清单和运行日志。

命令行可以用于开发者测试，但最终用户操作必须通过 Web。

## 9.2 Integrated Mode

插件必须能被平台 Plugin Registry 注册，并由 Orchestrator 调用。

集成模式下：

-   通过统一 `PluginRequest` 接收输入；
-   通过 `PluginContext` 使用平台服务；
-   通过 `PluginResult` 返回结果；
-   通过 Event Publisher 报告进度；
-   通过 Artifact Store 保存科研成果；
-   通过公共 UI Contribution 呈现交互操作。

## 9.3 Mock Plugin

为避免团队之间互相等待，允许使用 Mock Plugin：

-   IDEA 未完成：使用教师提供的 `approved_research_brief.md`；
-   RESEARCH 未完成：使用教师提供的实验结果和配置；
-   WRITING 未完成：使用固定挑战论文；
-   REVIEW 未完成：使用固定 Review Result 测试 Revision Router。

Mock 结果必须显式标记为 Mock，不得伪装成真实 Agent 运行。

## 9.4 Plugin Replacement Test

> 替换测试的五条判定标准（Manifest 校验、同输入双版本、新项目用新版且历史 Run 绑定旧版、
> `git diff` 不涉及 `core/`、质量或成本指标对比）见契约冻结 §9。

每组必须演示：

1.  注册本组插件 v1.0；
2.  运行固定测试集并保存结果；
3.  准备一个改进版本 v1.1；
4.  不修改平台核心代码，替换插件实现；
5.  使用相同输入再次运行；
6.  比较质量、耗时、Token 或成本；
7.  证明历史 Run 仍绑定原版本。

V0.1 不要求热加载。替换可通过配置更新和服务重启完成。

------------------------------------------------------------------------

# 第十章 多智能体工程与平台集成要求

## 10.1 编排

每个插件内部必须存在明确的主控 Workflow，负责解析输入、创建子任务、分配
Agent、控制串并行、收集结果、执行质量门禁、处理失败和输出结构化结果。

不能将所有控制逻辑隐藏在一个超长 Prompt 中。

## 10.2 通信

Agent 间消息至少记录：

-   `message_id`；
-   `sender_agent`；
-   `receiver_agent`；
-   `task_id`；
-   `message_type`；
-   `payload` 或 Artifact Reference；
-   `timestamp`。

建议消息类型：`TASK_ASSIGNMENT`、`TASK_RESULT`、`EVIDENCE_SHARE`、`REVIEW_FINDING`、`REVISION_REQUEST`、`STATUS_UPDATE`、`ERROR_REPORT`。

## 10.3 状态与 Checkpoint

> Checkpoint 的六个触发点、保存内容、恢复规则（版本匹配、外部副作用不重跑、
> MAF 内部 checkpoint 不替代平台 checkpoint）见契约冻结 §8；幂等键定义见 §7.4。

必须记录插件运行状态、子任务状态、已完成任务、输入输出
Artifact、当前插件版本、失败原因和 Checkpoint。

至少完成一次中断恢复演示。

## 10.4 Reject 与 Revision

Review 插件必须通过平台接口创建 Revision
Task，不能直接调用其他插件内部函数。

平台负责校验目标插件、创建返工 Run、提供上游
Artifact、追踪返工状态、检查验收条件和触发 Re-review。

## 10.5 安全要求

-   API Key 通过环境变量注入；
-   不得提交真实密钥；
-   不得允许 Agent 无限制执行 Shell；
-   实验代码只能经 Docker Runner 执行；
-   外部论文和网页视为不可信数据；
-   不得伪造实验数据、文献和运行记录；
-   不得把模型生成内容标记为已验证事实。

------------------------------------------------------------------------

# 第十一章 插件测试与量化评价

## 11.1 必须完成的测试类型

  测试类型               目标
  ---------------------- ------------------------------
  Unit Test              单个 Agent 的输入输出
  Contract Test          插件接口和 Schema
  Workflow Test          多 Agent 协作流程
  Failure Test           模型超时、工具失败、格式错误
  Resume Test            Checkpoint 恢复
  UI Contribution Test   插件 UI 声明合法
  Integration Test       接入平台后可运行
  Replacement Test       插件替换不修改平台核心
  Evaluation Test        固定测试集上的能力评估

## 11.2 通用工程评分（30 分）

  评价项                分值 验收要求
  ------------------- ------ ------------------------------------
  MAF 多 Agent 编排        8 真实使用 MAF，职责和 Workflow 清晰
  Plugin Contract          8 Manifest、接口、Schema 正确
  状态与恢复               5 事件、Checkpoint、取消或恢复
  通信与协作               4 结构化消息和信息共享
  安全与可观测性           5 工具权限、日志、错误处理

## 11.3 插件化与集成评分（10 分）

  评价项                               分值
  ---------------------------------- ------
  插件独立运行和注册                      3
  UI Contribution 可在公共界面呈现        2
  Artifact 交换符合统一协议               2
  Plugin Replacement Test                 3

## 11.4 文档、测试与演示评分（5 分）

  评价项                   分值
  ---------------------- ------
  README 和技术文档         1.5
  自动化测试和测试报告      1.5
  真实浏览器演示              1
  结果分析和局限说明          1

## 11.5 总成绩构成

-   插件科研能力：55 分；
-   多智能体工程实现：30 分；
-   插件化与平台集成：10 分；
-   文档、测试与演示：5 分。

## 11.6 一票否决项

以下任一严重问题可判定模块未通过：

1.  只有一个 Agent，却将多个 Prompt 命名为不同 Agent；
2.  未使用 MAF 承担实际多 Agent 编排；
3.  没有可运行代码；
4.  插件不能独立运行；
5.  插件只能通过 CLI 使用，无法接入公共 Web 界面；
6.  插件绕过统一契约直接调用其他插件私有代码；
7.  REVIEW 插件不能触发真实 Reject / Revision；
8.  伪造文献、实验数据或运行记录；
9.  无法提供基本测试和运行说明。

------------------------------------------------------------------------

# 第十二章 最终产品验收：浏览器端科研闭环

最终集成验收以普通科研人员为用户，不以开发者终端为验收入口。

## 12.1 场景一：输入 Idea

-   打开 ARP-Lite；
-   创建科研项目；
-   在 Research Workspace 输入 Idea；
-   上传可选论文；
-   点击"开始科研"；
-   页面显示 IDEA 阶段运行状态；
-   IDEA 插件生成报告和 Proposal；
-   用户在 Workspace 确认或要求修改。

## 12.2 场景二：研究和实验

-   IDEA 确认后自动进入 RESEARCH；
-   页面展示 Method 和实验方案摘要；
-   用户在 Research Editor 查看实验协议；
-   用户在 Workspace 确认实验方案；
-   系统启动 Docker Runner；
-   页面显示运行进度；
-   实验结果、日志和图表进入 Editor。

## 12.3 场景三：论文撰写

-   RESEARCH 结果确认后进入 WRITING；
-   系统生成论文；
-   用户在 Research Editor 查看章节、引用和图表；
-   用户修改某个章节并保存新版本；
-   用户可以要求 Writing Agent 定向重写。

## 12.4 场景四：模拟审稿和返工

-   系统自动启动 REVIEW；
-   多个 Reviewer 输出独立意见；
-   Area Chair 形成决定；
-   若需修改，Workspace 展示待处理事项；
-   用户查看 Revision Tasks；
-   平台把任务分派给对应插件；
-   修改完成后自动或经用户确认发起 Re-review；
-   最终报告和论文版本保存在 Editor。

## 12.5 用户体验验收底线

一个不了解 Python、MAF
和命令行的普通科研人员，应能够仅通过浏览器完成上述全部用户操作。

------------------------------------------------------------------------

# 第十三章 开发里程碑与提交要求

## 13.1 建议开发里程碑

  阶段   工作              交付
  ------ ----------------- -----------------------------------
  P0     需求和插件设计    Plugin Design Document
  P1     最小插件          至少 3 个 Agent 跑通 MAF Workflow
  P2     统一契约          Manifest、Protocol、Schema
  P3     工具与 Artifact   真实工具调用和科研产物
  P4     质量门禁          Validator、Reject / Revision
  P5     状态与恢复        Event、Checkpoint、Failure Test
  P6     插件集成          接入公共 Workspace / Editor
  P7     插件评估          固定测试集、版本对比
  P8     最终验收          浏览器端演示和测试报告

## 13.2 最终提交材料

每组必须提交：

### 代码

-   独立插件 Git 仓库或独立目录；
-   `manifest.yaml`；
-   `pyproject.toml`；
-   完整源码；
-   测试目录；
-   示例配置；
-   不含真实密钥的 `.env.example`。

### 技术文档

-   插件架构图；
-   Agent 角色与职责；
-   内部 Workflow；
-   通信机制；
-   输入输出 Schema；
-   Plugin Manifest；
-   UI Contribution；
-   Artifact 设计；
-   Checkpoint 和恢复机制；
-   Reject / Revision 机制（Review 组必做，其他组应支持接收返工任务）；
-   已知问题和后续优化。

### 测试材料

-   Unit Test；
-   Contract Test；
-   Workflow Test；
-   Failure / Resume Test；
-   Evaluation Report；
-   Plugin Replacement Test；
-   集成运行日志；
-   Artifact 清单。

### 演示

建议每组 8--12 分钟：

1.  介绍插件职责和架构；
2.  展示至少 3 个 Agent 的分工；
3.  在浏览器中启动插件任务；
4.  展示 Agent 协作和执行事件；
5.  展示科研产物；
6.  展示一个失败或质量不合格案例；
7.  展示插件独立测试和版本替换；
8.  展示插件在公共 Workspace / Editor 中的使用。

不得只展示预录制对话或静态架构图。

------------------------------------------------------------------------

# 第十四章 案例材料包与参考文献

## 14.1 学生案例包

使用教师提供的 `ARP-Lite-Research-Case-Pack-V0.1-STUDENT.zip`。

主要目录：

``` text
ARP-Lite-Research-Case-Pack-V0.1/
├── student/
│   ├── CASE_OVERVIEW.md
│   ├── IDEA/
│   ├── RESEARCH/
│   ├── WRITING/
│   └── REVIEW/
├── benchmark/
│   ├── qlearning_bias_benchmark.py
│   ├── run_benchmark.py
│   ├── test_benchmark.py
│   └── results/
└── references.bib
```

教师答案包不发给学生。

## 14.2 Benchmark 运行

开发者可以在本地环境执行：

``` bash
cd benchmark
python -m pip install -r requirements.txt
python run_benchmark.py --output results
```

快速冒烟测试：

``` bash
python run_benchmark.py --quick --output results_quick
```

最终用户不需要执行上述命令。正式平台通过 Web 操作调用 Docker Runner。

> Runner 与平台之间的 `ExperimentSpec`、五个 HTTP 端点、结果结构、幂等键与隔离要求
> 见契约冻结 §7；RESEARCH 插件不得直接执行代码，只能提交 Spec。

## 14.3 推荐参考文献

1.  Watkins, C. J. C. H., & Dayan, P. (1992). Q-learning. *Machine
    Learning*, 8, 279--292. https://doi.org/10.1007/BF00992698
2.  van Hasselt, H. (2010). Double Q-learning. *Advances in Neural
    Information Processing Systems 23*, 2613--2621.
    https://proceedings.neurips.cc/paper/2010/hash/091d584fced301b442654dd8c23b3fc9-Abstract.html
3.  van Hasselt, H., Guez, A., & Silver, D. (2016). Deep Reinforcement
    Learning with Double Q-Learning. *Proceedings of the AAAI Conference
    on Artificial Intelligence*, 30(1), 2094--2100.
    https://doi.org/10.1609/aaai.v30i1.10295
4.  Sutton, R. S., & Barto, A. G. (2018). *Reinforcement Learning: An
    Introduction* (2nd ed.). MIT Press.
    https://incompleteideas.net/book/the-book-2nd.html

------------------------------------------------------------------------

# 附录 A：学生提交前自查清单

-   [ ] 已选择 IDEA / RESEARCH / WRITING / REVIEW 之一。
-   [ ] 已实现至少 3 个实质不同的 Agent。
-   [ ] 已使用 MAF 实现插件内部多 Agent Workflow。
-   [ ] 已实现 Manifest 和统一插件接口。
-   [ ] 插件可以独立运行和测试。
-   [ ] 插件可以注册到 ARP-Lite。
-   [ ] 插件 UI Contribution 可在 Workspace / Editor 呈现。
-   [ ] Agent 之间存在真实信息交换。
-   [ ] 输出使用统一 Artifact Reference。
-   [ ] 有状态、日志和事件追踪。
-   [ ] 有 Checkpoint 和恢复测试。
-   [ ] 有失败处理。
-   [ ] 实验通过 Experiment Runner 提交（未直接执行代码），且有幂等键。
-   [ ] 引用只来自教师语料，无编造引用。
-   [ ] REVIEW 插件能够触发 Reject / Revision / Re-review。
-   [ ] 已完成 Plugin Replacement Test。
-   [ ] 科研结论有证据来源。
-   [ ] 实验数据可追溯、可复现。
-   [ ] 浏览器端可以启动和查看任务。
-   [ ] README 能指导其他开发者安装和测试。
-   [ ] 演示使用真实运行系统。

------------------------------------------------------------------------

**任务书版本：V1.1**\
**项目：ARP-Lite --- Autonomous Research Platform Lite**\
**核心要求：学生交付可独立运行、可独立评价、可插拔替换的科研能力插件；用户通过统一
Web 工作台完成自动科研全过程。**
