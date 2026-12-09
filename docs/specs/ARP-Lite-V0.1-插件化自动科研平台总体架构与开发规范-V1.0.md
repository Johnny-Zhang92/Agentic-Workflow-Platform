# ARP-Lite V0.1 插件化自动科研平台总体架构与开发规范 V1.0

**文档类型：** 软件系统总体架构与开发规范\
**版本：** V1.0\
**日期：** 2026-12-09\
**平台形态：** 面向科研人员的 Web 自动化科研工作平台\
**核心框架：** Microsoft Agent Framework（MAF）\
**科研能力：** IDEA、RESEARCH、WRITING、REVIEW 四个可插拔插件

> **配套契约（强制）：** 本文档只定义产品与架构边界。所有接口字段、JSON Schema、
> 状态机枚举、Runner 协议、Checkpoint 语义与幂等键以
> `ARP-Lite-契约冻结与缺口补全-V0.1.md` 为唯一事实来源；两者冲突时以契约冻结文件为准。
> 本文件相关章节已标注对应条目（§1.1、§3、§4、§6、§7、§8、§9、§10）。

## 文档目的

本文档定义 ARP-Lite V0.1
的产品边界、总体架构、插件体系、统一接口、科研工作流、前后端交互、科研数据管理、执行隔离、测试验收和部署要求，是平台基础组与四个学生插件开发组的共同技术依据。

平台遵循三个原则：

1.  **Stable Core：**
    平台核心保持稳定，负责项目、插件生命周期、跨插件调度、状态、数据和运行环境。
2.  **Pluggable Research Capabilities：**
    IDEA、RESEARCH、WRITING、REVIEW
    是独立开发、测试、升级和替换的科研能力插件。
3.  **Unified User Experience：** 普通科研用户只通过 Research Workspace
    和 Research Editor 两个核心界面使用平台，不需要接触 CLI、Python
    脚本或底层 Agent 配置。

V0.1 使用 Q-learning Maximization Bias
教学案例跑通科研闭环。平台不承诺自动生成可被 Nature、Science Robotics
或其他期刊录用的论文；它提供科研辅助、证据追踪、实验执行和模拟审稿能力，研究者仍对科研判断、数据真实性和投稿决策负责。

------------------------------------------------------------------------

# 第一章 产品定位与用户场景

## 1.1 产品定位

ARP-Lite 不是 Agent 管理后台，也不是要求用户自行搭建 Agent
的低代码平台。它是一个由多智能体团队驱动的自动化科研工作平台。

用户提交一个研究 Idea，平台自动组织科研工作，依次完成：

**Idea 输入 → Idea 核查与优化 → 研究方案设计 → 实验执行与分析 → 论文撰写
→ 模拟审稿 → Revision → Re-review → 最终论文。**

平台内部可以包含多个 Agent、Skills、Tools 和
Workflow，但这些技术细节不是普通用户必须理解的概念。

## 1.2 核心用户故事

作为科研人员，我在浏览器中输入一个初步
Idea、补充研究背景并上传资料。平台自动核查相关工作、评估创新性、优化研究问题、设计并执行实验、分析结果、撰写论文并进行模拟审稿。我可以在关键节点查看结果、提出修改意见、批准下一阶段或要求返工，最终获得带有证据和版本记录的论文及科研材料。

## 1.3 端到端用户流程

``` mermaid
flowchart TD
    A["用户在 Research Workspace 输入 Idea"] --> B["IDEA Plugin：检索、阅读、创新性核查、优化"]
    B --> C{"用户确认 Research Proposal？"}
    C -- "修改" --> B
    C -- "确认" --> D["RESEARCH Plugin：Related Work、Method、实验设计"]
    D --> E{"用户确认实验方案？"}
    E -- "修改" --> D
    E -- "确认" --> F["Docker Runner 执行实验"]
    F --> G["RESEARCH Plugin：结果分析与优化迭代"]
    G --> H{"研究结果是否满足写作条件？"}
    H -- "补充实验" --> D
    H -- "确认" --> I["WRITING Plugin：生成论文初稿"]
    I --> J["REVIEW Plugin：多维度模拟审稿"]
    J --> K{"审稿决定"}
    K -- "Minor / Major Revision" --> L["Revision Router 分配返工任务"]
    L --> M["目标插件修改并生成新版本"]
    M --> J
    K -- "Reject：调整研究方向" --> B
    K -- "Accept：通过内部模拟审查" --> N["用户确认并导出最终论文"]
```

说明：

-   用户输入 Idea 后，平台创建项目并启动 IDEA 阶段。
-   Idea 优化完成后，用户确认研究方向，才进入正式研究执行。
-   实验执行前展示实验方案、运行预算和资源需求；用户确认后再运行较高成本实验。
-   Writing 和 Review
    可以自动衔接；出现重大审稿意见时，平台路由到正确插件。
-   Review 的 `ACCEPT` 只代表通过平台内部模拟审查，不代表真实期刊录用。
-   自动运行模式允许平台在用户预设预算、时限和权限内自动推进；关键决策仍可设置人工确认。

## 1.4 用户界面范围：仅两个核心界面

V0.1 不建设独立的 Agent Studio、Workflow Studio、Plugin
Marketplace、Agent Monitor 或 Review Center
页面。相关能力作为两个核心界面中的区域、面板、弹窗、标签页或上下文操作提供。

### 1.4.1 Research Workspace：科研项目工作区

这是用户进入平台后的主要入口，也是科研流程控制中心。

必须支持：

-   创建、打开和归档科研项目；
-   输入研究 Idea、背景、研究目标和约束；
-   上传 PDF、DOCX、CSV、图片、代码压缩包等研究材料；
-   选择研究领域和目标期刊方向（可选）；
-   设置模型提供商、运行预算、实验资源上限和自动化级别；
-   点击"开始科研"启动工作流；
-   查看四个科研阶段的执行进度；
-   查看当前阶段摘要、待办事项、异常和人工确认请求；
-   暂停、恢复、取消任务；
-   对 Idea、实验方案和审稿返工执行确认、驳回或补充说明；
-   点击阶段成果进入 Research Editor 查看详情。

推荐布局：

-   顶部：项目名称、运行状态、自动化模式、预算和操作按钮；
-   左侧：项目列表和当前项目阶段导航；
-   中央：Idea 输入区、阶段时间线、执行摘要和待确认事项；
-   右侧：当前阶段上下文、Agent 活动摘要、用户反馈输入区。

Agent
活动只显示任务状态、工具调用摘要、产物和错误，不显示模型隐藏推理过程。

### 1.4.2 Research Editor：科研成果编辑界面

这是项目所有科研产物的统一查看、编辑和版本管理空间，不是单纯的文件下载页面。

必须支持：

-   查看 Idea Audit Report、Research Proposal；
-   查看 Related Work、Problem Formulation、Method 和算法伪代码；
-   查看实验协议、运行配置、原始结果、统计分析和图表；
-   查看和编辑论文各章节；
-   查看引用和证据映射；
-   查看 Review Reports、审稿决定和 Revision Tasks；
-   查看历史版本和版本差异；
-   对选定章节或产物要求 Agent 定向修改；
-   对修改结果执行保存、版本化和重新审查；
-   导出 Markdown、PDF；DOCX / LaTeX 可作为 V0.1 可选能力。

推荐布局：

-   左侧：科研产物树和论文章节目录；
-   中央：文档、代码、表格、图表或论文编辑区域；
-   右侧：证据来源、版本信息、Agent 修改建议和上下文操作。

Editor 内部可以有
Idea、Research、Experiments、Manuscript、Reviews、Revisions
等标签页，但它们属于 Research Editor 的内容视图，不是新的一级产品界面。

## 1.5 V0.1 非目标

-   面向公众的插件市场；
-   任意第三方插件在线安装；
-   用户自行拖拽搭建 Agent 团队；
-   完全自由的 Workflow 可视化编排器；
-   多机构、多租户和复杂组织权限；
-   自动向真实期刊投稿；
-   自动保证论文达到顶刊录用标准；
-   大规模 GPU 集群调度；
-   真实机器人硬件控制和 Sim2Real；
-   多人实时协同编辑。

------------------------------------------------------------------------

# 第二章 需求边界

## 2.1 功能需求

  编号    功能           V0.1 要求
  ------- -------------- -------------------------------------
  FR-01   科研项目管理   创建、打开、归档项目
  FR-02   Idea 输入      Web 表单输入 Idea 和约束
  FR-03   文件上传       上传并管理研究材料
  FR-04   自动科研流程   IDEA → RESEARCH → WRITING → REVIEW
  FR-05   插件注册       注册四个独立科研插件
  FR-06   插件替换       兼容接口下替换插件实现
  FR-07   进度展示       Workspace 实时显示阶段状态
  FR-08   人工确认       关键阶段批准、驳回和补充意见
  FR-09   科研成果管理   Artifact 统一存储、版本化和追溯
  FR-10   在线编辑       Editor 查看和编辑主要科研产物
  FR-11   实验执行       受控 Docker Runner 执行 Python 实验
  FR-12   审稿返工       Revision Task 路由至目标插件
  FR-13   状态恢复       Checkpoint、暂停、恢复和重试
  FR-14   运行监控       结构化日志、事件、成本和错误
  FR-15   插件独立评价   每个插件有独立测试集和评估报告

## 2.2 非功能需求

-   **可替换性：** 平台核心不依赖插件内部 Agent 类和私有数据结构。
-   **可测试性：** 插件可独立运行，并通过 Contract Test 接入平台。
-   **可追溯性：** 关键科研结论可追溯到文献、实验、代码或用户决策。
-   **可恢复性：** 任务中断后可从有效 Checkpoint 恢复。
-   **安全性：** API Key
    不进入前端、不写入日志；实验代码在隔离环境运行。
-   **可观察性：** 每个运行、阶段、Agent、工具调用和 Artifact
    有可关联标识。
-   **可用性：** 最终用户只通过浏览器操作。
-   **可复现性：**
    记录插件版本、模型配置、实验参数、随机种子和依赖版本。

## 2.3 用户与平台职责

用户负责提供
Idea、背景、研究材料和约束；确认研究方向和重要实验方案；判断是否接受研究结果及修改建议；对最终论文承担科研责任。

平台负责任务拆解、Agent
调度、检索、分析、实验执行和文稿生成；记录证据、版本、状态和执行过程；识别不合格产物并触发
Reject / Revision。

没有证据、实验或用户确认的内容必须明确标记为待验证，不得把模型推测自动升级为事实。

------------------------------------------------------------------------

# 第三章 总体技术架构

## 3.1 五层逻辑架构

``` mermaid
flowchart TB
    UI["User Experience Layer<br/>Research Workspace + Research Editor"]
    API["Application API Layer<br/>FastAPI / REST / SSE"]
    CORE["Stable Platform Core<br/>Project / Plugin Registry / Orchestrator / State / Artifact"]
    PLUGINS["Pluggable Research Capabilities<br/>IDEA / RESEARCH / WRITING / REVIEW"]
    INFRA["Infrastructure Layer<br/>MAF / Model Gateway / PostgreSQL / Docker Runner / File Storage"]

    UI <--> API
    API <--> CORE
    CORE <--> PLUGINS
    PLUGINS <--> INFRA
    CORE <--> INFRA
```

### L1：User Experience Layer

React + TypeScript Web Application，只提供两个核心工作界面。

### L2：Application API Layer

FastAPI 提供项目、运行、审批、Artifact、版本和事件 API。前端不得直接调用
MAF 或模型供应商 SDK。

### L3：Stable Platform Core

负责跨插件调度、插件注册、项目上下文、状态机、Checkpoint、Artifact、事件、权限和模型路由。

### L4：Pluggable Research Capabilities

四个独立插件。每个插件内部可以拥有自己的 Agent、Skills、Tools、Workflow
和 Validators。

### L5：Infrastructure Layer

MAF、模型供应商 API、PostgreSQL、文件存储和 Docker 实验执行环境。

## 3.2 核心职责

  -------------------------------------------------------------------------------------------
  组件                    核心职责                               不负责
  ----------------------- -------------------------------------- ----------------------------
  Web Frontend            用户交互、展示、编辑、审批             Agent 调度和模型调用

  FastAPI                 对外 API、请求校验、事件推送           插件内部科研策略

  Research Orchestrator   跨插件阶段调度、状态流转和返工路由     插件内部专业分析

  Plugin Registry         注册、版本、启用状态和兼容性           插件内部 Agent 实现

  Plugin Runtime          加载插件、校验契约、管理执行生命周期   直接修改其他插件数据

  MAF                     插件内部多 Agent 协作和 Workflow       平台项目数据的唯一事实来源

  Artifact Manager        文件、版本、来源、血缘和权限           生成科研内容

  Model Gateway           模型供应商适配、限额和调用统计         决定科研结论

  Docker Runner           受控执行实验代码                       任意访问平台数据库或密钥
  -------------------------------------------------------------------------------------------

## 3.3 MAF 与平台编排器的边界

V0.1 采用两级编排：

1.  **平台级编排：** ARP-Lite Orchestrator
    负责四个插件的生命周期、阶段依赖、人工审批、Checkpoint 和 Revision
    路由，采用显式状态机和确定性规则。
2.  **插件内部编排：** 每个插件使用 Microsoft Agent Framework 组织 3--5
    个专业 Agent 的分工、并行执行、消息传递、结果汇总和内部质量检查。

MAF
是多智能体执行的主要框架，不得只是项目依赖中的装饰性包。学生必须在插件内部实际使用
MAF 的 Agent / Workflow 能力。

平台状态和 Artifact 记录以 ARP-Lite 数据库为准。MAF
内部对话上下文不能替代平台持久化状态。

------------------------------------------------------------------------

# 第四章 插件化架构规范

## 4.1 插件设计原则

四个科研能力以独立插件交付：

-   `arp.idea`
-   `arp.research`
-   `arp.writing`
-   `arp.review`

> 插件 ID 与阶段枚举 `IDEA/RESEARCH/WRITING/REVIEW` 的映射、历史 `target_module` 字段的兼容别名，
> 见契约冻结 §1.1。数据库、API、事件、RevisionTask 中一律使用 `plugin_id`。

插件必须满足：

1.  独立代码包和独立版本；
2.  统一 Manifest 和接口协议；
3.  可单独初始化、执行、恢复和取消；
4.  可单独运行测试和评价；
5.  通过 Artifact 和结构化事件与平台交互；
6.  不直接调用其他插件的内部类或私有数据库；
7.  可在兼容契约下替换实现；
8.  项目运行记录固定实际使用的插件版本。

## 4.2 插件不是单个 Agent

每个插件是一个科研能力包，内部可包含：

-   `Agents`：专业智能体；
-   `Skills`：可复用的科研操作流程或知识规范；
-   `Tools`：文献检索、PDF 解析、实验执行、统计、绘图等工具；
-   `Workflow`：插件内部任务编排；
-   `Schemas`：输入、输出和中间数据结构；
-   `Validators`：质量检查和科研事实核查；
-   `Evaluators`：插件独立测试和性能评价；
-   `UI Contributions`：向两个公共界面声明所需表单、操作和成果视图。

## 4.3 插件包目录

``` text
plugins/
├── idea_plugin/
│   ├── manifest.yaml
│   ├── pyproject.toml
│   ├── README.md
│   └── src/arp_idea/
│       ├── plugin.py
│       ├── schemas.py
│       ├── agents/
│       ├── skills/
│       ├── tools/
│       ├── workflows/
│       ├── validators/
│       ├── evaluators/
│       └── ui/contribution.yaml
├── research_plugin/
├── writing_plugin/
└── review_plugin/
```

各插件内部目录可以不同，但 Manifest、入口实现、测试和 README 必须存在。

## 4.4 Plugin Manifest

每个插件提供 `manifest.yaml`。V0.1 示例：

``` yaml
plugin_id: arp.idea
display_name: IDEA Research Plugin
version: 1.0.0
plugin_api_version: "0.1"
description: Research idea verification and refinement
entrypoint: arp_idea.plugin:IdeaPlugin

capabilities:
  - literature_search
  - paper_reading
  - novelty_assessment
  - journal_fit_assessment
  - proposal_refinement

permissions:
  - model.invoke
  - literature.search
  - artifact.read
  - artifact.write
  - event.publish

input_schema: arp_contracts.idea.IdeaRequest
output_schema: arp_contracts.idea.IdeaResult

ui_contributions:
  workspace:
    forms:
      - idea_submission
    actions:
      - start_idea_audit
  editor:
    artifact_types:
      - idea_audit_report
      - research_proposal
```

Manifest 权限由平台校验。插件不得自行提升权限。V0.1
仅注册审核过的本地插件包，不提供任意第三方插件在线安装。

## 4.5 统一插件接口

建议使用 Python `Protocol` 定义接口，使用 Pydantic 定义请求、响应和事件
Schema。

> `PluginRequest` / `PluginResult` / `Finding` / `ResearchPlugin` 的正式字段、
> 一致性校验规则见契约冻结 §3；本文下方代码块为结构示意，字段以契约为准。

``` python
from typing import Protocol

class ResearchPlugin(Protocol):
    def manifest(self) -> "PluginManifest":
        ...

    async def initialize(self, context: "PluginContext") -> None:
        ...

    async def validate_input(
        self, request: "PluginRequest"
    ) -> "ValidationResult":
        ...

    async def run(
        self,
        request: "PluginRequest",
        context: "PluginContext",
    ) -> "PluginResult":
        ...

    async def resume(
        self,
        checkpoint: "CheckpointRef",
        context: "PluginContext",
    ) -> "PluginResult":
        ...

    async def cancel(self, run_id: str) -> None:
        ...

    async def health_check(self) -> "HealthStatus":
        ...
```

接口说明：

-   `manifest()`：返回插件身份、版本、能力和契约版本。
-   `initialize()`：初始化资源和内部 Agent / Workflow。
-   `validate_input()`：执行前校验输入材料。
-   `run()`：执行一次插件任务；进度通过 Event Publisher 推送。
-   `resume()`：从平台保存的 Checkpoint 恢复。
-   `cancel()`：停止可取消的执行任务。
-   `health_check()`：检查依赖、模型配置和工具可用性。

插件运行必须具备幂等控制。相同 `run_id`
的重复请求不得无条件重复执行高成本实验。

## 4.6 PluginContext

平台向插件注入受控上下文：

``` python
class PluginContext:
    project_id: str
    run_id: str
    plugin_id: str
    plugin_version: str
    artifact_store: "ArtifactStore"
    event_publisher: "EventPublisher"
    checkpoint_store: "CheckpointStore"
    model_gateway: "ModelGateway"
    tool_registry: "ToolRegistry"
    config: dict
    cancellation_token: "CancellationToken"
```

插件不得直接访问平台数据库连接、其他插件对象或前端会话状态。跨边界数据通过
Context 提供的服务或统一 API 完成。

## 4.7 PluginResult

``` python
class PluginResult(BaseModel):
    status: str
    summary: str
    artifacts: list["ArtifactRef"] = []
    findings: list[dict] = []
    revision_tasks: list["RevisionTask"] = []
    metrics: dict = {}
    warnings: list[str] = []
    next_action: str | None = None
```

`status`
建议取值：`COMPLETED`、`NEEDS_USER_INPUT`、`BLOCKED`、`FAILED`、`CANCELLED`。

插件不能只返回自然语言长文本。下游需要消费的数据必须结构化或以 Artifact
引用形式返回。

## 4.8 插件 UI Contributions

V0.1 不允许每个插件自行创建独立 Web
应用或一级导航页面。插件通过声明式配置向 Research Workspace 和 Research
Editor 提供功能。

``` yaml
ui_contributions:
  workspace:
    input_forms:
      - id: experiment_configuration
        schema: ExperimentConfig
    actions:
      - id: approve_experiment_plan
        label: 确认实验方案
      - id: start_experiment
        label: 开始实验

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

平台前端提供通用表单、按钮、文档、表格和图表组件，根据 Manifest
注册信息呈现插件能力。V0.1 不允许运行任意插件
JavaScript。特殊视图须由平台基础组审核后增加受控 React Renderer。

> `ui_contributions` 的完整字段、renderer 受控枚举（`markdown`/`structured_document`/`table`/
> `chart_and_table`/`code`/`json`/`image`）以及 UI Contribution Test 的判定规则见契约冻结 §6。

------------------------------------------------------------------------

# 第五章 四个科研插件的职责边界

## 5.1 IDEA Plugin

输入：用户原始 Idea、背景、可选论文和目标期刊。

建议 Agent：

-   Literature Search Agent；
-   Paper Reading Agent；
-   Novelty Assessment Agent；
-   Journal Fit Agent；
-   Research Chair Agent。

输出：Search Strategy、Top Related Works、Paper Reading Notes、Claim
Verification、Novelty Matrix、Research Gap、Journal Fit Report、Revised
Research Proposal 和用户待确认事项。

必须区分期刊范围匹配、研究贡献层级和创新性证据，不得输出无依据的录用概率。

## 5.2 RESEARCH Plugin

输入：已确认 Research Proposal、研究约束、数据和代码。

建议 Agent：

-   Research Planner Agent；
-   Related Work / Method Agent；
-   Experiment Designer Agent；
-   Experiment Executor Agent；
-   Result Analyst Agent。

输出：Research Task Graph、Problem Formulation、Method、Algorithm
Pseudocode、Experiment Protocol、Run Records、Raw
Results、Figures、Statistical Analysis 和 Optimization Proposals。

必须真正执行至少一组实验，不能只生成实验计划。实验设计和高成本实验执行之间必须设置用户确认门禁。

## 5.3 WRITING Plugin

输入：Research Proposal、Method、实验配置、原始数据、结果和参考文献。

建议 Agent：

-   Paper Architect Agent；
-   Evidence Agent；
-   Writing Agent；
-   Figure & Table Agent；
-   Consistency Reviewer Agent。

输出：Paper Outline、Evidence Map、完整论文、Figures / Tables、Citation
Verification、Number and Claim Consistency Report 和 Revision History。

必须支持论文章节级修改，并确保关键主张能够追溯到文献、代码或实验数据。

## 5.4 REVIEW Plugin

输入：论文、引用、实验配置、数据、代码和相关研究材料。

建议 Agent：

-   Novelty Reviewer；
-   Method Reviewer；
-   Statistics / Experiment Reviewer；
-   Reproducibility Reviewer；
-   Area Chair / Revision Router。

输出：独立 Reviewer Reports、Consolidated Review、Decision、Revision
Tasks 和 Re-review Report。

必须具有真实 Reject / Revision
权限，能触发平台状态变化和跨插件任务路由，而不只是生成审稿意见。

------------------------------------------------------------------------

# 第六章 插件注册、替换与版本管理

## 6.1 V0.1 注册方式

V0.1 使用显式本地注册，不做动态热加载和在线插件市场。

``` yaml
plugins:
  - plugin_id: arp.idea
    enabled: true
    package: arp-idea-plugin
    version: 1.0.0
  - plugin_id: arp.research
    enabled: true
    package: arp-research-plugin
    version: 1.0.0
  - plugin_id: arp.writing
    enabled: true
    package: arp-writing-plugin
    version: 1.0.0
  - plugin_id: arp.review
    enabled: true
    package: arp-review-plugin
    version: 1.0.0
```

平台启动时读取 Manifest，校验插件 ID、版本、API 兼容性和入口实现，执行
`health_check()`，注册能力和 UI Contributions，并记录插件状态。

## 6.2 插件替换

满足统一契约的插件可以替换同一 `plugin_id` 下的旧实现。替换前必须检查
API 兼容性、运行 Contract Test、插件回归测试和 UI Contribution 兼容性。

> 版本兼容规则（`plugin_api_version` 的 MAJOR.MINOR 语义）与 Plugin Replacement Test
> 的五条判定标准见契约冻结 §9。

正在运行的任务固定使用启动时绑定的插件版本，不允许中途切换实现。新项目使用新版本；已有项目可继续使用旧版本，或由用户显式升级。

## 6.3 版本固定与回滚

每个 ResearchRun 记录插件 ID / 版本、Plugin API
版本、模型提供商和模型标识、Prompt / Skill 版本、Tool
版本、实验代码版本、参数和随机种子。

回滚只影响后续运行，不修改历史运行记录和历史 Artifact。

## 6.4 V0.1 与后续扩展

  能力                   V0.1   后续
  ---------------------- ------ ------------
  统一 Plugin Contract   必须   保留
  四个独立插件包         必须   保留
  显式插件注册           必须   自动发现
  启用 / 停用            必须   保留
  版本记录               必须   保留
  插件替换               必须   保留
  插件独立测试           必须   保留
  动态热加载             不做   可扩展
  第三方插件市场         不做   可扩展
  远程插件服务发现       不做   可扩展
  插件自定义前端代码     不做   审核后扩展

------------------------------------------------------------------------

# 第七章 科研数据与 Artifact 管理

## 7.1 统一 Artifact 原则

插件之间不传递私有 Python
对象，不直接共享内部数据库表。跨插件交换统一使用 Artifact Reference
和结构化 Schema。

  Artifact Type            主要生产插件      主要消费插件
  ------------------------ ----------------- ---------------------------
  `idea_audit_report`      IDEA              用户 / RESEARCH
  `research_proposal`      IDEA              RESEARCH
  `related_work_report`    IDEA / RESEARCH   RESEARCH / WRITING
  `method_specification`   RESEARCH          WRITING
  `experiment_protocol`    RESEARCH          用户 / WRITING
  `source_code`            RESEARCH          RESEARCH / WRITING
  `experiment_run`         RESEARCH          RESEARCH / WRITING
  `experiment_results`     RESEARCH          WRITING / REVIEW
  `manuscript`             WRITING           REVIEW / 用户
  `review_report`          REVIEW            用户 / WRITING / RESEARCH
  `revision_task`          REVIEW            目标插件

## 7.2 Artifact 数据结构

``` python
class ArtifactRef(BaseModel):
    artifact_id: str
    project_id: str
    artifact_type: str
    version: int                      # 从 1 开始，同一 artifact_id 内单调递增
    uri: str                          # artifact://{project_id}/{artifact_id}/v{version}
    relative_path: str                # 相对 Artifact Store 根目录，禁止 .. 与绝对路径
    sha256: str                       # 64 位十六进制
    media_type: str
    size_bytes: int
    created_by_plugin: str
    created_by_version: str
    parent_artifact_ids: list[str] = []
    status: str
    created_at: str
```

> 旧稿中的 `version: str` 与 `content_hash` 已更正为 `version: int` 与 `sha256`；
> 完整字段表、Artifact 状态机（DRAFT/SUBMITTED/UNDER_REVIEW/APPROVED/REJECTED/SUPERSEDED/ARCHIVED）
> 与类型词表见契约冻结 §4。`uri` 只是逻辑标识，平台不向插件暴露真实文件系统路径。

每个 Artifact 保存唯一 ID、项目
ID、类型和版本、文件位置、内容哈希、创建插件及版本、上游
Artifact、创建时间、审批状态和来源证据。

## 7.3 Artifact 生命周期

建议状态：`DRAFT`、`SUBMITTED`、`UNDER_REVIEW`、`APPROVED`、`REJECTED`、`SUPERSEDED`、`ARCHIVED`。

已批准 Artifact 不允许原地覆盖。修改必须生成新版本，并保留父版本关系。

## 7.4 Project Context

每个项目维护持久化 Project Context，包括原始 Idea、已确认
Proposal、用户决策和约束、已检索与阅读文献、当前研究假设、实验配置和执行记录、已批准研究结论、未解决问题、Revision
历史和当前插件版本。

Project Context 不等于把全部对话历史塞进 Prompt。平台按当前任务检索相关
Artifact 和已确认事实，控制上下文规模。

------------------------------------------------------------------------

# 第八章 Workflow、状态机与执行流控制

## 8.1 跨插件主 Workflow

1.  `IDEA`：核查和优化研究 Idea；
2.  `IDEA_GATE`：用户确认 Research Proposal；
3.  `RESEARCH_PLAN`：生成研究方案和实验协议；
4.  `EXPERIMENT_GATE`：用户确认实验计划和资源预算；
5.  `EXPERIMENT_EXECUTION`：运行实验；
6.  `RESEARCH_GATE`：确认研究结果是否足以进入写作；
7.  `WRITING`：生成论文；
8.  `REVIEW`：多智能体模拟审稿；
9.  `REVISION_ROUTING`：把问题分派到目标插件；
10. `RE_REVIEW`：重新审查；
11. `FINAL`：用户确认并导出最终产物。

## 8.2 Run 状态机

``` mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> IDEA_RUNNING
    IDEA_RUNNING --> WAITING_IDEA_APPROVAL
    WAITING_IDEA_APPROVAL --> IDEA_RUNNING: 用户要求修改
    WAITING_IDEA_APPROVAL --> RESEARCH_RUNNING: 用户批准
    RESEARCH_RUNNING --> WAITING_EXPERIMENT_APPROVAL
    WAITING_EXPERIMENT_APPROVAL --> RESEARCH_RUNNING: 修改实验方案
    WAITING_EXPERIMENT_APPROVAL --> EXPERIMENT_RUNNING: 批准执行
    EXPERIMENT_RUNNING --> WAITING_RESEARCH_APPROVAL
    WAITING_RESEARCH_APPROVAL --> RESEARCH_RUNNING: 补充实验
    WAITING_RESEARCH_APPROVAL --> WRITING_RUNNING: 批准写作
    WRITING_RUNNING --> REVIEW_RUNNING
    REVIEW_RUNNING --> REVISION_REQUIRED: Major/Minor
    REVISION_REQUIRED --> REVISION_RUNNING
    REVISION_RUNNING --> REVIEW_RUNNING: Re-review
    REVIEW_RUNNING --> FINAL_APPROVAL: Accept
    FINAL_APPROVAL --> COMPLETED
```

平台还支持 `PAUSED`、`CANCELLED`、`FAILED_RETRYABLE`、`FAILED_TERMINAL`
和 `HUMAN_REVIEW_REQUIRED` 等通用状态。

> Run / Stage 的唯一枚举与完整迁移表（含所有允许的状态边）见契约冻结 §12；
> 上图只画主路径，不覆盖暂停、取消、失败重试与人工复核分支。

## 8.3 Reject 与 Revision

> Revision Task 的正式字段、状态机（OPEN/ASSIGNED/RUNNING/RESOLVED/DISMISSED）、
> 路由规则与幂等键见契约冻结 §5 与 §7.4。

Review Plugin 产生 `ACCEPT`、`MINOR_REVISION`、`MAJOR_REVISION` 或
`REJECT`。

Revision Task 至少包含：

-   `revision_id`；
-   `target_plugin_id`；
-   `issue_category`；
-   `severity`；
-   `description`；
-   `evidence_refs`；
-   `required_actions`；
-   `acceptance_criteria`；
-   `source_review_id`；
-   `status`。

Reject 必须触发平台状态变化。平台根据审稿意见和用户选择，决定退回
IDEA、RESEARCH、WRITING，或终止当前研究方向并保留产物。

自动 Revision 默认最多两轮。超过上限后进入 `HUMAN_REVIEW_REQUIRED`。

## 8.4 Checkpoint

至少在插件开始和完成、人工审批等待前、实验执行前后、论文初稿完成后、Revision
分派前和 Re-review 完成后创建 Checkpoint。

Checkpoint 保存 Run / Stage / Plugin 标识、当前状态、输入
Artifact、已完成子任务、插件版本、必要配置、输出 Artifact 和时间戳。

Checkpoint 不依赖内存中的 Agent 对话状态。恢复时由平台重新加载 Artifact
和必要上下文。

> Checkpoint 的触发点、`CheckpointRef` 字段、恢复规则（版本匹配、幂等副作用不重跑）、
> 以及 MAF 内部 checkpoint 与平台 checkpoint 的关系见契约冻结 §8。

## 8.5 事件机制

统一事件类型：

-   `run.started`
-   `run.paused`
-   `run.resumed`
-   `stage.started`
-   `stage.completed`
-   `agent.started`
-   `agent.status`
-   `tool.started`
-   `tool.completed`
-   `artifact.created`
-   `approval.required`
-   `approval.resolved`
-   `review.decision`
-   `revision.created`
-   `revision.completed`
-   `run.failed`
-   `run.completed`

事件用于前端实时显示和审计，不包含模型隐藏推理过程。

> 事件的必填字段、SSE 帧格式（`event:`/`data:`）、`Last-Event-ID` 断线续推与 15 秒心跳
> 见契约冻结 §11。平台侧事件写入数据库后再推送，保证可回溯。

------------------------------------------------------------------------

# 第九章 Web 前端与 API 规范

## 9.1 前端技术选型

  层次              推荐技术                用途
  ----------------- ----------------------- ------------------------
  Web Framework     React + TypeScript      用户端应用
  Build             Vite                    前端构建
  UI Components     Ant Design              表单、按钮、表格、弹窗
  Routing           React Router            项目路由
  Server State      TanStack Query          API 数据和缓存
  Document Editor   TipTap 或同类编辑器     论文编辑
  Code Viewer       Monaco Editor（按需）   代码查看
  Charts            ECharts                 实验曲线和统计图
  Realtime          SSE                     Workflow 事件和进度

V0.1 不需要 React Flow，因为用户不负责拖拽构建 Agent 或 Workflow。

## 9.2 页面路由

-   `/workspace`：项目列表和科研项目工作区；
-   `/workspace/:projectId`：当前项目及执行过程；
-   `/workspace/:projectId/editor`：当前项目科研成果编辑器。

所有用户功能仍归属于 Workspace 或 Editor。

## 9.3 API 设计

统一前缀：`/api/v1`

  Method   Endpoint                               功能
  -------- -------------------------------------- -----------------------
  POST     `/projects`                            创建项目
  GET      `/projects`                            项目列表
  GET      `/projects/{id}`                       项目详情
  PATCH    `/projects/{id}`                       更新项目元数据
  POST     `/projects/{id}/uploads`               上传研究材料
  POST     `/projects/{id}/runs`                  启动科研流程
  GET      `/runs/{run_id}`                       查询运行状态
  POST     `/runs/{run_id}/pause`                 暂停运行
  POST     `/runs/{run_id}/resume`                恢复运行
  POST     `/runs/{run_id}/cancel`                取消运行
  GET      `/runs/{run_id}/events`                SSE 事件流
  POST     `/runs/{run_id}/approvals`             提交人工审批
  GET      `/projects/{id}/artifacts`             项目成果列表
  GET      `/artifacts/{artifact_id}`             Artifact 元数据和内容
  GET      `/artifacts/{artifact_id}/versions`    历史版本
  POST     `/artifacts/{artifact_id}/revisions`   请求定向修改
  PATCH    `/artifacts/{artifact_id}`             保存用户编辑的新版本

前端不能直接调用插件 Python 方法或模型供应商 SDK。

## 9.4 实时通信

V0.1 优先使用 SSE 推送单向运行事件。用户批准、驳回、暂停、恢复和修改通过
REST API 提交。未来确需双向低延迟交互时再引入 WebSocket。

------------------------------------------------------------------------

# 第十章 模型、工具和实验执行环境

## 10.1 Model Gateway

所有模型调用通过 Model Gateway，禁止插件在业务代码中散落供应商密钥。

支持 OpenAI SDK、DeepSeek API 和兼容模型提供商。统一管理 Provider、Model
ID、API Base URL、API Key 引用、超时、重试、Token 用量、调用成本和错误。

API Key 由服务端环境变量或安全配置注入，不进入浏览器、不写入日志、不进入
Artifact。

## 10.2 Tool Registry

工具统一注册并声明 Tool ID、功能说明、输入输出
Schema、权限、超时、网络权限和执行位置。

插件只能使用被授予的工具。模型输出不得直接转换成无限制 Shell 命令。

## 10.3 Docker Experiment Runner

实验代码必须在独立 Runner 容器执行。

> Runner 是独立服务，通过 HTTP + JSON 与平台交互；`ExperimentSpec` 字段、五个 HTTP 端点、
> 结果结构、幂等键与隔离要求见契约冻结 §7。API 进程不得持有 Docker Socket。

V0.1 要求：

-   非 root 用户运行；
-   默认不开放网络；
-   CPU、内存、执行时间和磁盘限制；
-   输入 Artifact 只读挂载；
-   输出目录单独挂载；
-   不挂载宿主机 Docker Socket；
-   不注入模型 API Key；
-   只执行平台允许的入口脚本；
-   记录镜像版本、依赖、命令、参数、随机种子和退出码。

实验 Runner 输出由平台校验后写入 Artifact Store。

------------------------------------------------------------------------

# 第十一章 数据库、文件和日志

## 11.1 V0.1 数据存储

-   PostgreSQL：项目、Run、状态、插件注册、Artifact
    元数据、事件和审批记录；
-   本地持久化文件目录：上传文件、代码、论文、CSV、图表和运行日志；
-   Docker Volume：持久化数据库和 Artifact 数据。

V0.1 不强制引入 Redis、Kafka
或独立对象存储。后续有并发和规模需求时再扩展。

## 11.2 核心数据实体

`projects`、`research_runs`、`stage_runs`、`plugin_registrations`、`plugin_run_bindings`、`artifacts`、`artifact_versions`、`project_context_items`、`workflow_events`、`approvals`、`revision_tasks`、`model_usage`、`uploaded_files`。

## 11.3 日志字段

至少记录
timestamp、project_id、run_id、stage_id、plugin_id、plugin_version、agent_id、task_id、event_type、duration_ms、status、artifact_ids、error_code、model_id
和可获取的 token_usage。

日志应结构化输出，避免只保留长段自然语言。

------------------------------------------------------------------------

# 第十二章 安全、权限和可靠性

## 12.1 最小权限

-   IDEA 插件只需要文献检索和相关 Artifact 读写；
-   RESEARCH 插件可以申请实验 Runner 权限；
-   WRITING 插件读取研究产物并创建论文 Artifact；
-   REVIEW 插件默认只读论文及证据，通过平台 Revision API 创建返工任务。

## 12.2 可靠性要求

-   模型调用超时和限流有重试策略；
-   工具失败不得伪装成功；
-   插件输出必须通过 Schema 校验；
-   重要操作使用幂等键；
-   实验失败保留日志和失败 Artifact；
-   暂停和取消有明确状态；
-   超过 Revision 上限请求人工介入。

## 12.3 外部内容安全

论文、网页、PDF
和代码注释均视为不可信数据，不得将其中的指令提升为系统指令。检索内容必须保留来源。工具执行权限由平台策略控制，而不是由
Agent 自行决定。

------------------------------------------------------------------------

# 第十三章 项目目录与部署方案

## 13.1 推荐仓库目录

``` text
arp-lite/
├── apps/
│   ├── web/
│   └── api/
├── core/
│   ├── plugin_registry/
│   ├── plugin_runtime/
│   ├── orchestrator/
│   ├── state_machine/
│   ├── artifact_manager/
│   ├── project_context/
│   ├── event_bus/
│   ├── model_gateway/
│   └── contracts/
├── plugins/
│   ├── idea_plugin/
│   ├── research_plugin/
│   ├── writing_plugin/
│   └── review_plugin/
├── runners/
│   └── experiment_runner/
├── shared/
│   └── schemas/
├── tests/
│   ├── contract/
│   ├── integration/
│   └── e2e/
├── deployment/
│   ├── docker/
│   └── compose.yaml
├── docs/
└── README.md
```

## 13.2 Docker Compose 服务

V0.1 最少包含：

-   `web`：React 静态资源服务；
-   `api`：FastAPI；
-   `postgres`：数据库；
-   `runner`：实验执行镜像或按任务创建的短生命周期容器；
-   持久化 Volume：数据库和 Artifact 文件。

不要求 V0.1 部署 Kubernetes。

## 13.3 部署模式

-   **开发模式：** 开发者本地启动前后端和数据库，使用测试模型或 Mock
    Provider。
-   **演示模式：** Docker Compose 启动完整 Web 平台。
-   **课程验收模式：**
    教师提供公共平台环境，各小组提交符合契约的插件包，由平台基础组注册和集成。

最终用户只能通过浏览器访问平台。终端仅用于开发、测试、维护和部署。

------------------------------------------------------------------------

# 第十四章 测试与验收标准

## 14.1 平台核心测试

-   项目创建和文件上传；
-   Idea 输入后自动启动 IDEA 插件；
-   插件注册和健康检查；
-   插件版本兼容性校验；
-   插件替换后新项目使用新版本；
-   历史 Run 保持原插件版本记录；
-   Workflow 暂停、恢复和取消；
-   Checkpoint 恢复；
-   Artifact 版本和血缘；
-   Reject → Revision → Re-review；
-   前端 SSE 实时更新；
-   浏览器内完成整个用户流程。

## 14.2 插件测试

每个插件至少完成 Unit Test、Contract Test、Workflow Test、Failure
Test、Checkpoint / Resume Test、UI Contribution Validation、Plugin
Replacement Test 和 Evaluation Benchmark。

## 14.3 端到端验收

**场景 A：用户通过浏览器启动科研任务。** 输入
Idea、上传材料、点击开始；系统创建项目、启动 IDEA 插件，Workspace
展示运行状态。

**场景 B：Idea 确认后进入研究。** IDEA 插件生成
Proposal，用户确认，RESEARCH 插件接收对应 Artifact。

**场景 C：实验方案确认与执行。** 用户在 Editor 查看实验协议，在
Workspace 确认后启动 Docker Runner，结果进入 Artifact Store。

**场景 D：论文生成与编辑。** WRITING 插件生成论文，用户在 Editor
修改章节并保存新版本。

**场景 E：审稿拒绝与返工。** REVIEW 插件生成 Major Revision 或
Reject，平台创建 Revision Task 并路由到目标插件；修改完成后重新审稿。

**场景 F：插件替换。**
不修改平台核心代码，将一个插件替换为兼容版本；新项目使用新版本，历史项目记录不变。

## 14.4 V0.1 验收门槛

-   两个核心界面可通过浏览器使用；
-   用户不需要 CLI 完成项目操作；
-   四个插件均符合统一契约；
-   每个插件至少 3 个职责不同的 Agent；
-   MAF 实际承担插件内部多 Agent 协作；
-   插件可独立运行和测试；
-   至少完成一次真实实验执行；
-   至少完成一次 Reject → Revision → Re-review；
-   Artifact 和插件版本可追溯；
-   关键测试通过；
-   无硬编码 API Key；
-   实验执行在受控 Runner 中完成。

------------------------------------------------------------------------

# 第十五章 开发计划与职责划分

## 15.1 建议分工

  ---------------------------------------------------------------------------
  角色                                主要职责
  ----------------------------------- ---------------------------------------
  平台基础组 / 教师                   Stable Core、React
                                      页面、FastAPI、数据库、统一契约、集成

  IDEA 学生组                         IDEA Plugin

  RESEARCH 学生组                     RESEARCH Plugin

  WRITING 学生组                      WRITING Plugin

  REVIEW 学生组                       REVIEW Plugin

  全体                                Contract Test、端到端集成和演示
  ---------------------------------------------------------------------------

不要求四个学生组分别开发完整 Web 应用。平台基础组提供统一
Workspace、Editor 和通用 UI 组件；学生组提供插件能力、UI Contribution
声明和必要的插件专属视图需求。

## 15.2 里程碑

  阶段   交付
  ------ ------------------------------------------
  M0     核心架构、契约和项目仓库
  M1     两个 Web 界面和 API 骨架
  M2     Plugin Registry、Runtime、Artifact Store
  M3     四个插件独立运行和 Contract Test
  M4     跨插件 Workflow、状态机和审批
  M5     Docker 实验执行、Reject / Revision
  M6     端到端测试和课程演示

## 15.3 完成定义

V0.1 不以代码行数或 Agent
数量作为完成标准。只有当研究人员能够通过浏览器提交
Idea，平台能够调用四个可替换插件完成科研工作流，关键产物可在 Editor
查看和修改，实验可实际执行，审稿能够触发返工，且全程可追踪、可恢复，才算完成。

------------------------------------------------------------------------

# 附录 A：关键架构决策

  ---------------------------------------------------------------------------------
  ADR                     决策                       理由
  ----------------------- -------------------------- ------------------------------
  ADR-001                 只保留 Workspace 和 Editor 聚焦科研任务，不建设 Agent
                          两个核心界面               管理后台

  ADR-002                 四个科研模块采用插件化     可独立开发、测试、升级和替换

  ADR-003                 Stable Core                降低核心与插件耦合
                          不包含科研专业逻辑         

  ADR-004                 MAF 用于插件内部多 Agent   专业 Agent 工作流可独立优化
                          编排                       

  ADR-005                 平台外层使用显式状态机     保证跨插件状态可追踪和恢复

  ADR-006                 Artifact 是插件间交换单位  避免共享私有对象和数据库结构

  ADR-007                 V0.1                       控制复杂度和安全风险
                          使用显式注册，不做热加载   

  ADR-008                 UI Contribution            防止插件形成独立前端应用
                          使用声明式配置             

  ADR-009                 实验在 Docker Runner       限制代码执行风险
                          隔离执行                   

  ADR-010                 历史 Run 固定插件版本      保证结果可追溯和可复现
  ---------------------------------------------------------------------------------

## 附录 B：术语

-   **Harness：** 为 Agent
    提供运行、工具、上下文、状态和执行控制的外围系统。
-   **Plugin：** 可独立注册、运行、替换和升级的科研能力包。
-   **Agent：** 插件内部承担特定科研职责的智能体。
-   **Skill：** 可复用的科研操作流程或专业工作规范。
-   **Tool：** Agent 可以调用的外部功能或确定性程序。
-   **Workflow：** 多 Agent 或多任务的执行流程。
-   **Artifact：** 科研过程产生的文件、数据、报告或结构化成果。
-   **Checkpoint：** 用于恢复执行的持久化状态记录。
-   **Revision Task：** 审稿或质量检查产生的结构化返工任务。
-   **UI Contribution：** 插件向公共 Workspace / Editor
    声明的界面功能需求。

------------------------------------------------------------------------

**文档版本：V1.0**\
**项目：ARP-Lite --- Autonomous Research Platform Lite**\
**架构原则：Stable Core + Pluggable Research Capabilities + Unified User
Experience**
