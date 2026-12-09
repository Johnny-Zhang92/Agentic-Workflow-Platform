# ARP-Lite Agentic Workflow Platform 产品定位与总体架构设计 V2.0

**文档类型：** 产品定义与软件系统总体架构设计\
**版本：** V2.0\
**日期：** 2026-12-09\
**项目代号：** ARP-Lite\
**产品定位：** 开放式 Agent 能力与工作流平台（Agentic Workflow
Platform）\
**实施策略：** 在现有 M1 垂直切片上渐进式演进，不推倒重写

------------------------------------------------------------------------

## 0. 文档目的与结论

本文档将 ARP-Lite
从"四个固定科研插件组成的自动科研应用"重新定位为"允许用户开发、注册、组合和优化
Agent 能力的通用工作流平台"。

**核心产品定义：**

> ARP-Lite 是一个开放式 Agent
> 能力与工作流平台。用户可以安装或自主开发插件，将
> Agent、Tool、Skill、Connector、Validator 和 Workflow
> 等能力组件组合成特定任务的工作流，并通过统一的运行环境完成执行、监控、评估和持续优化。

科研自动化是平台的第一个垂直解决方案，不再是平台唯一的业务范围。

### 0.1 本次架构决策

  ----------------------------------------------------------------------------------------
  主题                                V2.0 决策
  ----------------------------------- ----------------------------------------------------
  产品定位                            通用 Agent 能力与工作流平台

  项目名称                            暂时保留 ARP-Lite 作为工程代号

  插件数量                            不设固定上限

  插件来源                            官方插件、用户自研插件；社区分发后续扩展

  安装单位                            Plugin Package

  工作流调用单位                      Capability

  能力类型                            Agent、Tool、Skill、Connector、Validator、Workflow

  工作流                              用户可创建、编辑、测试、发布和版本化

  可视化                              提供 Workflow Studio

  Agent Runtime                       MAF 为首选适配器，不成为平台契约的一部分

  平台编排                            ARP-Lite Workflow Engine 负责通用节点调度和持久化

  安全                                用户插件在独立 Worker / Sandbox 中执行

  第一批示范插件                      IDEA、RESEARCH、WRITING、REVIEW

  通用性验收                          科研工作流和办公文档工作流均可在不修改 Core
                                      的情况下运行
  ----------------------------------------------------------------------------------------

### 0.2 现有 M1 的继承原则

现有 M1 已具备 React Workspace / Editor、FastAPI、Plugin
Registry、Plugin Runtime、Artifact、事件 /
SSE、状态机、四个科研插件和独立 Experiment Runner；README 还记录了 Mock
与真实模型闭环、插件注册和测试结果。V2.0
必须以仓库当前真实代码为迁移基线，不得仅根据本设计文档假设某项功能已经实现。

现有 M1 中以下资产应优先复用：

-   `apps/web`：React 前端；
-   `apps/api`：FastAPI；
-   `core/contracts`、`registry`、`runtime`、`orchestrator`、`artifact`、`events`；
-   `plugins/arp.idea`、`arp.research`、`arp.writing`、`arp.review`；
-   `runners/`：实验执行服务；
-   PostgreSQL 数据和现有 Artifact；
-   已有测试、运行证据和部署配置。

当前 M1 的已实现能力、未实现能力及其边界以项目 README
和实际代码为准。尤其要注意：README 已将插件级
Checkpoint/Resume、容器隔离、文件上传与 PDF
解析、多用户权限等列为后续事项，不能在 V2.0 规划中把它们误写成 M1
已完成能力。

------------------------------------------------------------------------

# 第一章 产品定位与边界

## 1.1 从垂直科研应用到通用平台

旧定位：

-   用户提交科研 Idea；
-   平台按 IDEA → RESEARCH → WRITING → REVIEW 固定顺序运行；
-   四个插件分别承担四个固定阶段。

新定位：

-   用户可以创建任意领域的任务；
-   用户可以选择已有 Workflow，也可以从空白画布创建；
-   用户可以从 Capability Center 选择不同插件暴露的能力；
-   Workflow Engine 按用户定义的图结构调度节点；
-   同一个 Capability 可以被多个 Workflow 复用；
-   一个 Workflow 可以作为另一个 Workflow 的子流程；
-   平台统一管理运行状态、权限、事件、Checkpoint、Artifact 和评估结果。

平台不内置"科研阶段"作为核心状态枚举。科研流程、办公自动化流程、数据分析流程都应是普通
Workflow Definition。

## 1.2 目标用户

  用户角色                 主要目标
  ------------------------ ----------------------------------------------
  普通任务用户             输入任务、选择工作流、查看执行结果、处理审批
  Workflow Designer        组合能力节点、设计分支和循环、测试工作流
  Plugin Developer         开发、打包、导入、调试和升级插件
  Platform Administrator   管理插件权限、运行环境、模型和资源
  Evaluator                建立测试集，比较不同工作流和插件版本

V2.0 初期以单用户 /
小团队内网环境为目标。多租户、组织级权限和公开市场不属于第一阶段必做范围。

## 1.3 产品核心能力

### Build：构建能力

-   插件包创建、导入、校验、测试和版本管理；
-   插件可以暴露多个 Capability；
-   支持 Agent、Tool、Skill、Connector、Validator 和 Workflow；
-   提供 Python SDK 和模板；
-   插件可独立运行和替换。

### Compose：编排工作流

-   从 Capability Center 选择节点；
-   通过画布连接节点；
-   配置输入输出映射；
-   支持顺序、并行、条件、循环、子工作流和人工审批；
-   工作流可以保存、版本化、复制和发布。

### Run：执行与观测

-   启动、暂停、恢复、取消 Workflow Run；
-   观察节点状态、Agent 活动摘要和 Tool 调用；
-   查看输入输出、日志、错误、Token、成本和耗时；
-   支持人工审批和异常恢复；
-   所有成果以 Artifact 管理。

### Optimize：评估与优化

-   建立 Workflow Benchmark 和 Evaluation Dataset；
-   对比不同 Workflow / Plugin / Model 版本；
-   评估质量、成本、时延、成功率和人工介入率；
-   生成优化建议；
-   创建候选版本，评估通过后由用户批准发布。

## 1.4 非目标

V2.0 第一阶段不建设：

-   面向互联网的开放插件市场；
-   无审核的第三方插件自动安装；
-   Kubernetes 级大规模分布式调度；
-   任意语言插件的统一原生执行；
-   自动修改并发布生产 Workflow；
-   无限制的 Agent 自主 Shell / 网络访问；
-   复杂多人实时协同编辑；
-   自动保证科研成果达到任何期刊录用标准。

------------------------------------------------------------------------

# 第二章 核心概念与对象模型

## 2.1 Plugin Package

Plugin Package 是安装、升级、分发和回滚的单位。一个 Package
可以包含一个或多个 Capability。

例如 `research-assistant` 包可以暴露：

-   `literature.search`：Agent；
-   `paper.read`：Agent；
-   `citation.verify`：Tool；
-   `research.survey`：Workflow；
-   `citation.quality`：Validator。

Plugin Package 有独立 ID、版本、依赖、权限声明、入口和完整性哈希。

## 2.2 Capability

Capability 是 Workflow 节点实际调用的能力单位。每个 Capability
必须有稳定的全限定 ID、类型、输入 Schema、输出
Schema、执行策略和权限声明。

建议 ID 形式：

``` text
<namespace>.<domain>.<capability>
```

示例：

``` text
research.literature.search
document.pdf.extract
data.csv.profile
writing.manuscript.draft
review.paper.consistency_check
```

## 2.3 六种能力类型

  ------------------------------------------------------------------------------------------------
  类型                    定义                                             默认是否可直接作为
                                                                           Workflow 节点
  ----------------------- ------------------------------------------------ -----------------------
  Agent                   使用模型进行推理、规划、工具调用或协作的智能体   是

  Tool                    具有明确输入输出的确定性函数或外部操作           是

  Skill                   Agent 可加载的知识、指令、方法和操作规范         否；通常附着于 Agent

  Connector               外部系统、数据源或服务的连接适配器               通常通过其 Tool
                                                                           暴露为节点

  Validator               对输入或输出进行规则、数据或模型辅助校验         是

  Workflow                多节点组成的复合流程，可被其他流程调用           是，作为 Subworkflow
                                                                           节点
  ------------------------------------------------------------------------------------------------

Skill 不应简单等同于 Tool。Skill 通常是 Agent
的可复用知识和行为规范；只有在 Skill 明确声明可执行入口和 I/O Schema
时，才允许包装成可独立调用的节点。

Connector 不应被直接暴露为无限制网络访问能力。Connector 通过具体 Tool
暴露经过授权的操作。

## 2.4 Workflow

Workflow
是由节点、边、数据映射、条件和运行策略构成的可版本化定义。Workflow
是用户可编辑、可测试、可发布的核心资产。

## 2.5 Workflow Run 与 Node Run

-   Workflow Run：一次完整工作流执行实例；
-   Node Run：一次节点执行实例；
-   Capability Binding：节点运行时绑定的插件版本和 Capability 版本；
-   Artifact：执行产生的文件、结构化数据、图表和文档；
-   Checkpoint：可用于恢复 Workflow Run 的持久化状态；
-   Event：运行期间产生的结构化事件；
-   Evaluation Run：基于测试集对 Workflow 或 Capability 的评估实例。

------------------------------------------------------------------------

# 第三章 总体架构

## 3.1 五层架构

``` mermaid
flowchart TB
    UX["L1 User Experience<br/>Workspace / Workflow Studio / Capability Center / Run Monitor & Editor"]
    API["L2 Application API<br/>FastAPI / REST / SSE"]
    CORE["L3 Platform Core<br/>Registries / Workflow Engine / Policy / State / Artifact / Trace"]
    EXT["L4 Extension Ecosystem<br/>Official Plugins / User Plugins / Solution Packs"]
    RT["L5 Execution Runtime & Infrastructure<br/>MAF Adapter / Plugin Workers / Sandbox / Models / PostgreSQL / Storage"]

    UX <--> API
    API <--> CORE
    CORE <--> EXT
    CORE <--> RT
    EXT <--> RT
```

## 3.2 L1：User Experience

V2.0 规划四个核心区域：

1.  **Workspace：** 创建任务、选择 Workflow、提交输入、查看项目和结果；
2.  **Workflow Studio：** 可视化设计、配置、验证、调试和发布 Workflow；
3.  **Capability Center：** 浏览、导入、开发、测试、启停和升级插件；
4.  **Run Monitor & Artifact Editor：**
    查看执行轨迹、节点详情、日志、审批和成果，编辑 Artifact。

原有 Research Workspace 和 Research Editor 的能力保留并融入 Workspace 与
Run Monitor / Artifact Editor。

## 3.3 L2：Application API

FastAPI 负责：

-   Workspace / Project API；
-   Plugin Package / Capability API；
-   Workflow Definition / Version API；
-   Workflow Run API；
-   Artifact API；
-   Approval API；
-   Event SSE API；
-   Evaluation API；
-   权限和配置 API。

前端不得直接访问数据库、MAF 或插件 Worker。

## 3.4 L3：Platform Core

  组件                    职责
  ----------------------- ----------------------------------------------
  Workspace Manager       用户工作空间、项目和任务上下文
  Plugin Registry         插件包安装、版本、状态和完整性
  Capability Registry     能力发现、Schema、权限和版本
  Workflow Registry       Workflow 定义、版本、发布和回滚
  Workflow Validator      节点、边、Schema、权限和依赖检查
  Workflow Compiler       将定义编译为可执行 Runtime Plan
  Workflow Engine         节点调度、依赖解析、分支、并行、循环和子流程
  Run State Manager       Workflow / Node 状态和状态迁移
  Checkpoint Manager      持久化和恢复
  Artifact Manager        文件、版本、来源和数据血缘
  Event & Trace Manager   事件、执行轨迹和审计
  Policy Manager          权限、网络、工具和资源策略
  Model Gateway           模型提供商适配、限额、成本和调用记录
  Evaluation Manager      Benchmark、测试集、指标和版本比较

## 3.5 L4：Extension Ecosystem

-   First-party Plugins：平台维护的官方插件；
-   User Plugins：用户自主开发和导入；
-   Community Plugins：未来经过审核的社区插件；
-   Solution Packs：预置 Workflow、插件组合、数据模板和评估集。

Solution Pack 不是另一种 Agent。它是可以分发的解决方案包，包含 Workflow
Definition、依赖的 Plugin / Capability 版本、示例输入、Evaluation
Dataset 和说明文档。

## 3.6 L5：Execution Runtime

-   MAF Agent Runtime Adapter；
-   其他 Agent Framework Adapter（后续）；
-   Plugin Worker；
-   Tool Worker；
-   Experiment / Code Sandbox；
-   Model Provider；
-   PostgreSQL；
-   文件或对象存储；
-   Secret Store；
-   Monitoring。

## 3.7 平台级编排与 MAF 的边界

平台级 Workflow Engine 管理跨插件、跨 Worker 的任务图和持久化状态。MAF
用于执行 Agent 节点或插件内部多 Agent Workflow。

平台不能把 MAF 的 Agent
对话状态当成完整的业务状态，也不能把所有节点强制包装成 Agent。

推荐执行规则：

-   Tool 节点：直接调用 Tool Worker；
-   Agent 节点：由 Agent Runtime Adapter 调用 MAF 或其他适配器；
-   Agent Team / Composite Workflow：由插件内部 MAF Graph Workflow
    执行；
-   Skill：作为 Agent 上下文资源加载；
-   Connector：提供受控 Tool；
-   Validator：执行确定性或模型辅助校验；
-   Subworkflow：由平台 Workflow Engine 创建子 Run。

MAF 官方文档区分 Agent 与 Workflow：开放式推理任务适合
Agent，执行路径明确的流程适合 Workflow。MAF Graph Workflow
支持执行图、条件、并行、事件和 Checkpoint；V2.0 采用 Graph API 作为 MAF
适配器的主要实现基础，避免依赖当前标注为实验性的 Python Functional
Workflow API。

------------------------------------------------------------------------

# 第四章 用户界面与交互

## 4.1 Workspace

必须支持：

-   创建和管理工作空间、项目；
-   输入任务目标、背景、约束和附件；
-   选择已发布 Workflow；
-   填写 Workflow Input Form；
-   设置运行预算、超时和人工审批策略；
-   启动、暂停、恢复和取消；
-   查看运行摘要和成果；
-   进入 Run Monitor 查看详细过程。

## 4.2 Workflow Studio

核心能力：

-   新建空白 Workflow；
-   从模板创建；
-   从 Capability Center 拖入节点；
-   连接输入输出端口；
-   配置节点参数；
-   配置条件、并行、循环和审批；
-   查看 Schema 和数据映射；
-   静态验证 Workflow；
-   使用样例输入进行 Dry Run；
-   运行 Debug；
-   保存草稿、创建版本、发布和回滚。

V2.0 使用 React Flow / XYFlow 或同类节点图组件。节点 UI
由平台统一渲染，不允许插件注入任意前端脚本。

## 4.3 Capability Center

必须支持：

-   浏览已注册插件；
-   查看插件包和 Capability 详情；
-   查看输入输出 Schema、权限和依赖；
-   上传本地插件包；
-   执行 Manifest 校验；
-   查看安全扫描和测试状态；
-   安装、启用、停用和升级；
-   查看版本历史；
-   使用示例输入进行独立测试；
-   查看插件健康状态和运行记录。

V2.0 先支持本地 / 私有插件导入，不做公开市场。

## 4.4 Run Monitor & Artifact Editor

Run Monitor 展示：

-   Workflow Run 状态和整体进度；
-   节点图运行状态；
-   Agent 活动摘要；
-   Tool 调用和外部请求；
-   输入输出摘要；
-   错误、重试和耗时；
-   Token、模型和估算成本；
-   Checkpoint 和审批；
-   Artifact 列表和来源关系。

Artifact Editor 支持 Markdown、表格、图表、代码、JSON
和常见文档内容。修改后必须产生新版本，不允许覆盖已批准的历史 Artifact。

不得展示模型隐藏推理过程。只展示任务状态、工具调用、证据、结果摘要和可审计事件。

------------------------------------------------------------------------

# 第五章 数据模型与持久化

## 5.1 核心实体

  实体                     作用
  ------------------------ ----------------------------
  `workspaces`             工作空间
  `projects`               用户任务 / 项目
  `plugin_packages`        插件包身份
  `plugin_versions`        插件包版本、哈希和安装状态
  `capabilities`           插件暴露的能力
  `capability_versions`    能力版本和 Schema
  `workflow_definitions`   Workflow 身份
  `workflow_versions`      不可变的 Workflow 版本
  `workflow_runs`          Workflow 执行实例
  `node_runs`              节点执行实例
  `capability_bindings`    Run 使用的插件 / 能力版本
  `workflow_events`        结构化事件
  `checkpoints`            执行恢复状态
  `artifacts`              成果元数据
  `artifact_versions`      成果版本
  `approvals`              人工审批
  `secret_refs`            Secret 引用，不保存明文
  `evaluation_suites`      评估测试集
  `evaluation_cases`       评估用例
  `evaluation_runs`        评估运行和结果

## 5.2 版本固定

Workflow 发布时生成不可变版本。Workflow Run 启动时解析所有 Capability
依赖并生成 Lockfile，固定：

-   Workflow Version；
-   Plugin Package Version；
-   Capability Version；
-   Model Profile Version；
-   Skill Version；
-   Tool Version；
-   运行参数和策略版本。

运行期间不得悄悄替换依赖版本。

## 5.3 Artifact

Artifact 必须包含：

-   artifact_id；
-   workspace_id / project_id；
-   artifact_type；
-   version；
-   uri；
-   content_hash；
-   schema_version；
-   created_by_run_id / node_run_id；
-   producer_capability；
-   parent_artifact_ids；
-   status；
-   created_at。

大文件通过 URI 引用，不在节点间复制大段内容。跨节点传递使用 ArtifactRef
和结构化 JSON。

## 5.4 Checkpoint

Checkpoint 至少保存：

-   Workflow Definition Version；
-   Run 状态；
-   已完成 Node Run；
-   待执行节点；
-   节点输出 ArtifactRef；
-   当前循环迭代；
-   条件分支结果；
-   重试次数；
-   待审批请求；
-   插件和 Capability Lockfile；
-   外部副作用幂等键。

Checkpoint 必须持久化在平台控制的存储中。MAF 自身 Checkpoint 可作为
Agent 节点内部状态的一部分，但平台 Checkpoint 仍是跨插件 Run
恢复的业务事实来源。

## 5.5 执行语义

V2.0 不承诺跨任意外部系统的 exactly-once。默认采用可恢复的 at-least-once
调度，依靠：

-   节点幂等键；
-   Tool 的幂等声明；
-   外部副作用记录；
-   Artifact 去重；
-   完成状态检查；
-   失败后的人工补偿策略。

对于发送邮件、创建工单、修改数据库等副作用操作，必须显式声明是否需要审批、是否支持幂等以及失败如何补偿。

------------------------------------------------------------------------

# 第六章 安全与插件隔离

## 6.1 插件信任模型

用户插件代码视为不可信代码。不得在 FastAPI 主进程中直接 `import`
用户上传的插件并执行。

插件安装和运行分离：

1.  上传插件包；
2.  校验 Manifest 和版本；
3.  校验文件完整性；
4.  扫描依赖和危险权限；
5.  生成安装记录；
6.  在隔离 Worker 中启动；
7.  执行 Health Check；
8.  经用户或管理员批准后启用。

## 6.2 Worker 隔离

V2.0 要求：

-   非 root 用户；
-   默认只读根文件系统；
-   独立工作目录；
-   CPU、内存、PID、磁盘和运行时间限制；
-   默认拒绝任意外网；
-   只允许访问平台白名单服务；
-   不挂载宿主机 Docker Socket；
-   不访问平台数据库凭据；
-   不向插件暴露其他插件的 Secret；
-   日志脱敏；
-   Worker 可终止、重启和回收。

## 6.3 权限模型

权限按 Capability 声明，至少包括：

-   `model.invoke`；
-   `artifact.read` / `artifact.write`；
-   `network.domain:<domain>`；
-   `connector.<name>.<operation>`；
-   `runner.execute`；
-   `secret.use:<secret_ref>`；
-   `human_approval.request`；
-   `workflow.invoke:<workflow_id>`。

权限声明不等于自动授权。平台管理员或用户必须按策略批准。

## 6.4 高风险 Tool

Tool
的参数由模型生成时，必须在产生副作用前校验和授权。高风险操作必须使用最小权限和人工审批。模型不能自行扩大工具权限。

------------------------------------------------------------------------

# 第七章 部署与可运维性

## 7.1 V2.0 初期部署

Docker Compose 部署：

-   `web`；
-   `api`；
-   `postgres`；
-   `workflow-worker`；
-   `plugin-worker`；
-   `runner`；
-   `artifact-volume`。

Worker 可以按插件包或资源池部署。V2.0 不强制 Kubernetes。

## 7.2 监控指标

-   Workflow 成功率 / 失败率；
-   Node 成功率 / 失败率；
-   平均和 P95 耗时；
-   Agent / Tool 调用量；
-   Token 和模型费用；
-   重试次数；
-   人工审批次数；
-   Worker 资源占用；
-   插件启动失败率；
-   Checkpoint 恢复成功率。

## 7.3 日志与追踪

所有事件关联：

`workspace_id`、`project_id`、`workflow_id`、`workflow_version`、`run_id`、`node_id`、`node_run_id`、`plugin_id`、`plugin_version`、`capability_id`、`agent_id`、`tool_id`、`trace_id`。

记录状态、时间、耗时、输入输出
Artifact、错误码、模型、Token、成本和重试信息。不得记录 API Key
或不必要的敏感内容。

------------------------------------------------------------------------

# 第八章 从 M1 到 V2.0 的迁移方案

## 8.1 迁移原则

-   不删除 M1 历史 Run 和 Artifact；
-   不破坏现有四个科研插件；
-   先增加通用模型，再逐步替换固定枚举；
-   新旧 API 在迁移期可并存；
-   每个阶段都有回归测试和可回滚迁移。

## 8.2 主要迁移映射

  ----------------------------------------------------------------------------
  M1 旧概念               V2.0 新概念             迁移策略
  ----------------------- ----------------------- ----------------------------
  `plugin_id`             Plugin Package ID       保留

  四个固定 `stage`        Workflow Node ID        建立映射，逐步废弃固定枚举

  `ResearchPlugin`        Plugin SDK Extension    保留兼容适配层

  `stage_runs`            `node_runs`             迁移或兼容视图

  四插件固定主流程        `research_full_cycle`   转为普通 Workflow Definition
                          Workflow                

  Manifest                通用 Capability UI      兼容扩展
  `ui_contributions`      Schema                  

  `RevisionTask`          通用 Issue / Task /     保留旧接口适配
                          Route Event             

  Experiment Runner       Sandbox / Runner        保留并增强隔离
                          Capability              

  Research Editor         Artifact Editor         保留并泛化
  ----------------------------------------------------------------------------

## 8.3 第一条通用工作流

先把现有科研闭环迁移成：

`research.full_cycle.v1`

它只是一个预置 Workflow，不再是平台硬编码流程。

## 8.4 第二条跨领域工作流

新增办公文档示范流程：

`document.notice_to_brief.v1`

建议节点：

1.  文件输入；
2.  PDF / DOCX 解析；
3.  文档分类；
4.  信息提取；
5.  去重；
6.  冲突检测；
7.  活动简报生成；
8.  事实核查；
9.  人工审批；
10. 导出。

这条流程用于证明平台不依赖科研插件。

------------------------------------------------------------------------

# 第九章 版本规划与验收

## 9.1 里程碑

  -----------------------------------------------------------------------------------------------
  版本                    目标                    主要交付
  ----------------------- ----------------------- -----------------------------------------------
  M1                      科研垂直切片            已有基础，继续回归

  M2                      通用 Plugin /           SDK、Manifest V2、Registry、Worker
                          Capability              

  M3                      通用 Workflow Engine    DAG、节点状态、条件、并行、循环、审批、子流程

  M4                      Workflow Studio         画布、配置、校验、Debug、发布

  M5                      安全与运行隔离          插件沙箱、权限、Secret、资源控制

  M6                      Evaluation &            Benchmark、A/B、成本质量对比
                          Optimization            

  M7                      双工作流验收            科研与办公文档工作流均可运行
  -----------------------------------------------------------------------------------------------

## 9.2 V2.0 验收标准

-   平台 Core 不包含 IDEA / RESEARCH / WRITING / REVIEW 固定业务逻辑；
-   用户可导入一个新插件包；
-   插件可暴露至少两种 Capability 类型；
-   插件可独立测试；
-   插件运行在隔离 Worker；
-   用户可通过 Workflow Studio 创建一个新 Workflow；
-   Workflow 支持顺序、并行、条件、循环、人工审批和子工作流；
-   Run 可以暂停、恢复、取消；
-   Checkpoint 可恢复；
-   Artifact 有版本和来源；
-   用户可比较两个 Workflow 版本；
-   科研和办公文档两条流程都可运行；
-   不修改 Core 代码即可增加新的领域插件。

------------------------------------------------------------------------

# 附录 A：架构决策记录

  ADR       决策
  --------- ---------------------------------------------------------
  ADR-020   ARP-Lite 从科研垂直应用转为通用 Agent Workflow Platform
  ADR-021   Plugin Package 与 Capability 分离
  ADR-022   Skill 默认是 Agent 资源，不等同于 Tool
  ADR-023   Workflow Definition 为用户可编辑的一等资产
  ADR-024   平台 Engine 管理跨插件执行，MAF 管理 Agent 执行
  ADR-025   Plugin SDK 不绑定 MAF 内部类
  ADR-026   用户插件在隔离 Worker 中运行
  ADR-027   Run 启动时固定 Workflow / Plugin / Capability 版本
  ADR-028   科研闭环转为预置 Solution Workflow
  ADR-029   以科研和办公两条流程验证通用性

# 附录 B：参考资料

1.  Microsoft Agent Framework Overview:
    https://learn.microsoft.com/en-us/agent-framework/overview/
2.  Microsoft Agent Framework Workflow Concepts:
    https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/
3.  Microsoft Agent Framework Checkpoints:
    https://learn.microsoft.com/en-us/agent-framework/user-guide/workflows/checkpoints/
4.  Microsoft Agent Framework Tools:
    https://learn.microsoft.com/en-us/agent-framework/agents/tools/
5.  Microsoft Agent Framework GitHub:
    https://github.com/microsoft/agent-framework

**文档结束**
