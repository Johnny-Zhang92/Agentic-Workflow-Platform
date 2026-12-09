# ARP-Lite 通用 Workflow Engine 与可视化编排设计 V1.0

**文档类型：** 工作流定义、执行引擎和可视化设计规范\
**版本：** V1.0\
**适用平台：** ARP-Lite Agentic Workflow Platform V2.0\
**核心目标：** 用户自主组合 Capability，形成可执行、可恢复、可评估的
Workflow

------------------------------------------------------------------------

# 第一章 设计目标

## 1.1 核心目标

Workflow Engine 不再内置 IDEA → RESEARCH → WRITING → REVIEW
的固定阶段，而是执行用户创建或导入的 Workflow Definition。

平台必须支持：

-   顺序执行；
-   并行执行和汇聚；
-   条件分支；
-   有界循环；
-   子工作流；
-   人工审批；
-   失败重试；
-   暂停、恢复和取消；
-   Checkpoint；
-   Artifact 输入输出映射；
-   Run 追踪；
-   Workflow 版本管理。

## 1.2 设计边界

-   Workflow Engine 负责控制流、数据流和执行状态；
-   Capability 负责节点内部的专业工作；
-   Agent Runtime 负责 Agent 推理和协作；
-   Tool Runtime 负责确定性工具执行；
-   Artifact Manager 负责成果持久化；
-   Policy Manager 负责权限和资源限制。

不要让 Workflow Engine 直接编写科研逻辑，也不要让 Agent
自行决定是否跳过平台定义的审批门禁。

------------------------------------------------------------------------

# 第二章 Workflow Definition

## 2.1 Workflow 是一等平台资产

每个 Workflow 有：

-   `workflow_id`；
-   `name`；
-   `description`；
-   `version`；
-   `input_schema`；
-   `output_schema`；
-   `nodes`；
-   `edges`；
-   `policies`；
-   `dependencies`；
-   `evaluation_suite_refs`；
-   `created_by`；
-   `created_at`。

已发布 Workflow Version 不可原地修改。编辑产生新版本。

## 2.2 Workflow 节点类型

  节点类型           作用
  ------------------ ------------------------------
  `agent`            调用 Agent Capability
  `tool`             调用 Tool Capability
  `validator`        执行质量检查
  `transform`        执行平台批准的确定性数据转换
  `condition`        根据结构化数据选择分支
  `parallel`         并行分发任务
  `join`             等待多个分支完成并汇聚
  `loop`             有界重复执行子图
  `subworkflow`      调用另一个 Workflow
  `human_approval`   暂停等待用户审批
  `input`            Workflow 输入
  `output`           Workflow 输出

`Skill` 默认不是独立节点，而是 Agent 节点的附加配置。`Connector` 通过
Tool Capability 提供外部操作。

## 2.3 Node 定义

``` yaml
node_id: extract_information
type: agent
name: 信息提取
capability:
  id: document.notice.extract
  version: "1.2.0"

input_mapping:
  documents: "$.input.documents"

output_mapping:
  extracted_items: "$.output.items"

execution:
  timeout_seconds: 180
  retry:
    max_attempts: 2
    backoff: exponential
  on_failure: fail_workflow

resources:
  max_tokens: 12000
  max_cost_usd: 0.10
```

## 2.4 Edge 定义

``` yaml
edge_id: e1
from: parse_documents
to: classify_documents
when: null
```

条件边使用受限表达式，不允许执行任意 Python、Shell 或 `eval`。

示例 JSONLogic：

``` json
{
  "==": [
    {"var": "nodes.validate.output.status"},
    "PASS"
  ]
}
```

数据映射采用平台定义的 JSONPath 子集。所有映射必须在 Workflow Validate
阶段检查字段存在性和类型兼容性。

------------------------------------------------------------------------

# 第三章 Workflow DSL

## 3.1 完整示例：办公通知生成活动简报

``` yaml
workflow:
  workflow_id: document.notice_to_brief
  name: 多份通知生成活动简报
  version: "1.0.0"

  input_schema:
    type: object
    required: [documents]
    properties:
      documents:
        type: array
        items:
          type: object
          required: [artifact_id]

  nodes:
    - node_id: parse
      type: agent
      capability:
        id: document.pdf.extract
        version: "1.0.0"

    - node_id: classify
      type: agent
      capability:
        id: document.classify
        version: "1.0.0"

    - node_id: extract
      type: agent
      capability:
        id: document.notice.extract
        version: "1.0.0"

    - node_id: conflict_check
      type: validator
      capability:
        id: document.notice.conflict_check
        version: "1.0.0"

    - node_id: write_brief
      type: agent
      capability:
        id: document.brief.write
        version: "1.0.0"

    - node_id: approval
      type: human_approval
      config:
        title: "请确认活动简报"
        timeout_seconds: 86400

    - node_id: export
      type: tool
      capability:
        id: document.export.pdf
        version: "1.0.0"

  edges:
    - {from: parse, to: classify}
    - {from: classify, to: extract}
    - {from: extract, to: conflict_check}
    - {from: conflict_check, to: write_brief}
    - {from: write_brief, to: approval}
    - {from: approval, to: export}
```

该示例展示 Workflow Definition 的结构，不代表这些 Capability
已经随平台交付。运行前必须在 Capability Registry 中解析并验证所有依赖。

## 3.2 科研示范 Workflow

现有四个科研插件迁移为普通 Capability，并创建：

`research.full_cycle.v1`

该 Workflow 可以包含：

-   Idea Audit；
-   Research Proposal Approval；
-   Research Plan；
-   Experiment Approval；
-   Experiment Execution；
-   Results Validation；
-   Manuscript Draft；
-   Review；
-   Revision Routing；
-   Re-review。

这些节点只是预置解决方案，不再写入 Core 的固定状态枚举。

------------------------------------------------------------------------

# 第四章 Workflow Validate 与 Compile

## 4.1 静态校验

发布前检查：

1.  Workflow ID 和版本合法；
2.  Node ID 唯一；
3.  Edge 起点和终点存在；
4.  图结构不存在不允许的环；
5.  Loop 必须显式声明最大迭代次数；
6.  Capability 存在且版本兼容；
7.  节点输入 Schema 与上游输出 Schema 兼容；
8.  权限满足；
9.  所有必要输入有来源；
10. 输出节点可达；
11. 人工审批节点有处理策略；
12. 预算和超时配置合法。

## 4.2 Compile

Workflow Compiler 将 Definition 转为 Runtime Plan：

-   节点拓扑关系；
-   依赖解析；
-   Capability Version Lockfile；
-   输入输出映射计划；
-   并发计划；
-   条件分支；
-   重试和失败策略；
-   资源预算；
-   权限清单。

Compile 结果应可缓存，但 Workflow Version 或依赖变化时必须重新编译。

------------------------------------------------------------------------

# 第五章 Workflow Scheduler 与执行语义

## 5.1 节点调度

节点满足所有前置依赖后变为 READY。Scheduler 按并发上限和资源预算分配执行
Worker。

调度器必须考虑：

-   Workflow 级最大并发；
-   Workspace 级资源配额；
-   Plugin Worker 可用性；
-   Capability 限流；
-   模型请求限额；
-   节点优先级；
-   截止时间。

## 5.2 顺序执行

节点 B 依赖节点 A 的完成结果。只有 A 成功且输出 Schema 校验通过，B
才能进入 READY。

## 5.3 并行与汇聚

Parallel 节点可以将输入分发给多个子节点。Join 节点定义汇聚策略：

-   `all_success`：所有分支成功；
-   `any_success`：任一分支成功；
-   `quorum`：达到指定成功数量；
-   `collect_all`：收集全部成功和失败结果，由后续节点处理。

每个分支必须有独立 Node Run 和事件。

## 5.4 条件分支

Condition
节点只根据结构化结果执行安全表达式。表达式不允许访问网络、文件系统或调用函数。

未命中任何分支时，必须执行显式 Default Edge 或将 Run 标记为配置错误。

## 5.5 循环

Loop 必须声明：

-   最大迭代次数；
-   循环体；
-   终止条件；
-   每轮输入和输出映射；
-   超限后的处理策略。

禁止无上限循环。循环每轮都必须产生独立 Node Run 和 Checkpoint。

## 5.6 子工作流

Subworkflow 节点引用已发布 Workflow Version。子流程有独立 Run
ID，同时保留 Parent Run ID 和 Trace ID。

## 5.7 人工审批

人工审批节点进入 `WAITING_APPROVAL`，持久化请求和当前
Checkpoint。用户可以：

-   Approve；
-   Reject；
-   Request Changes；
-   Cancel。

审批结果作为结构化输入传回后续节点。超时策略必须明确为暂停、失败或默认拒绝，不能静默放行。

------------------------------------------------------------------------

# 第六章 状态机与执行流控制

## 6.1 Workflow Run 状态

``` text
CREATED
  -> VALIDATING
  -> QUEUED
  -> RUNNING
  -> WAITING_APPROVAL
  -> PAUSED
  -> SUCCEEDED / FAILED / CANCELLED / TIMED_OUT
```

允许的迁移由状态迁移表控制，任何非法迁移都应被拒绝并记录事件。

## 6.2 Node Run 状态

``` text
PENDING
READY
RUNNING
WAITING_APPROVAL
RETRYING
SUCCEEDED
FAILED
SKIPPED
CANCELLED
```

Node Run 状态不能代替 Workflow Run 状态。一个 Workflow 可以在部分节点
SUCCEEDED、部分节点 SKIPPED 时整体成功。

## 6.3 失败策略

每个节点必须声明：

-   `fail_workflow`；
-   `retry`；
-   `skip`；
-   `route_to_fallback`；
-   `wait_for_human`。

对于不可恢复错误，如 Schema 不兼容、权限拒绝、依赖不存在，不得无限重试。

## 6.4 重试

重试配置：

``` yaml
retry:
  max_attempts: 3
  backoff: exponential
  initial_delay_seconds: 2
  max_delay_seconds: 30
  retry_on:
    - MODEL_RATE_LIMIT
    - WORKER_TEMPORARY_UNAVAILABLE
```

所有重试必须可追踪，并记录尝试次数、错误原因和最终结果。

------------------------------------------------------------------------

# 第七章 Checkpoint 与恢复

## 7.1 Checkpoint 时机

至少在以下位置保存：

-   Workflow Run 创建后；
-   Node Run 状态迁移后；
-   节点成功或失败后；
-   并行分支完成后；
-   Loop 每轮完成后；
-   人工审批等待前；
-   人工审批结果写入后；
-   Workflow 暂停或取消时。

## 7.2 Checkpoint 内容

-   Workflow Version；
-   Run / Node Run 状态；
-   已完成节点；
-   待执行节点；
-   输入输出 ArtifactRef；
-   分支选择结果；
-   Loop 迭代计数；
-   重试计数；
-   待审批数据；
-   Capability Lockfile；
-   外部副作用和幂等键；
-   内部 Agent Runtime Checkpoint Reference。

## 7.3 恢复原则

-   只恢复同一 Workflow Version；
-   恢复时重新校验插件版本和权限；
-   已完成且输出有效的节点默认不重复执行；
-   对不确定是否已完成的外部副作用，必须查询幂等记录或请求人工处理；
-   Agent 内部状态与平台 Run 状态分开恢复；
-   Checkpoint 损坏时不得静默从头执行。

------------------------------------------------------------------------

# 第八章 Reject、Revision 与质量门禁

## 8.1 从科研专用机制泛化

Reject / Revision 不应作为 Workflow Engine
的专用科研状态。它应被抽象为：

-   Validator 输出 Issue；
-   Issue 包含严重度、证据和建议动作；
-   Workflow 根据 Issue 类型选择返工节点；
-   返工后再次运行 Validator；
-   超过最大返工次数时请求人工处理。

## 8.2 标准 ValidationResult

``` json
{
  "status": "NEEDS_REVISION",
  "issues": [
    {
      "issue_id": "ISS-001",
      "severity": "critical",
      "category": "data_consistency",
      "description": "正文样本量与原始数据不一致。",
      "evidence_refs": ["artifact://results/run-metadata"],
      "target_node": "revise_manuscript",
      "acceptance_criteria": [
        "正文数值与原始运行记录一致"
      ]
    }
  ]
}
```

## 8.3 返工路由

Workflow Definition 决定 Issue 路由。核心只负责创建返工任务、关联源
Issue、保留版本和触发下一轮。

Review Plugin 可以生成 `REJECT`，但平台只执行 Workflow 定义的 Reject
Branch，不将 Review Decision 写死在 Core。

------------------------------------------------------------------------

# 第九章 事件、通信与可观测性

## 9.1 事件模型

事件至少包含：

-   `event_id`；
-   `event_type`；
-   `timestamp`；
-   `trace_id`；
-   `workflow_id` / `workflow_version`；
-   `run_id`；
-   `node_id` / `node_run_id`；
-   `capability_id`；
-   `status`；
-   `payload_ref`；
-   `correlation_id`。

## 9.2 事件类型

-   `workflow.run.started`；
-   `workflow.run.completed`；
-   `workflow.run.failed`；
-   `node.ready`；
-   `node.started`；
-   `node.progress`；
-   `node.completed`；
-   `node.failed`；
-   `agent.started`；
-   `agent.completed`；
-   `tool.started`；
-   `tool.completed`；
-   `artifact.created`；
-   `approval.required`；
-   `approval.resolved`；
-   `checkpoint.created`；
-   `run.resumed`；
-   `run.cancelled`。

## 9.3 Agent 通信与平台事件的区别

Agent 间对话或消息属于 Runtime 内部协作信息；平台 Event
是可审计的执行事实。平台只记录必要的消息摘要、结构化任务、Artifact
Reference 和调用关系，不要求持久化所有内部对话全文。

------------------------------------------------------------------------

# 第十章 Workflow Studio 交互设计

## 10.1 页面结构

-   左侧：Capability Palette；
-   中间：Workflow Canvas；
-   右侧：Node Configuration；
-   底部：Validation / Debug / Run Output；
-   顶部：Workflow 名称、版本、保存、Validate、Test、Publish。

## 10.2 节点交互

用户从 Capability Palette 拖入节点，系统显示：

-   Capability 名称和类型；
-   输入端口；
-   输出端口；
-   权限要求；
-   版本；
-   资源预算；
-   健康状态。

连接节点时自动检查类型兼容性。不能兼容时提示用户插入 Transform 或修改
Schema。

## 10.3 Debug 模式

支持：

-   使用样例输入；
-   单节点执行；
-   从选定节点继续；
-   查看输入输出；
-   查看事件和错误；
-   模拟条件分支；
-   查看 Artifact；
-   查看 Token / Cost / Latency。

Debug Run 与正式 Run 分开标记，不能混淆正式产物。

## 10.4 发布流程

`Draft → Validate → Test → Publish`

发布后版本不可变。编辑已发布 Workflow 创建新版本。

------------------------------------------------------------------------

# 第十一章 API 设计

统一前缀 `/api/v1`。

  Method   Endpoint                        功能
  -------- ------------------------------- ------------------------
  POST     `/workflows`                    创建 Workflow
  GET      `/workflows`                    列表
  GET      `/workflows/{id}`               详情
  POST     `/workflows/{id}/versions`      创建新版本
  POST     `/workflows/{id}/validate`      静态校验
  POST     `/workflows/{id}/compile`       编译
  POST     `/workflows/{id}/publish`       发布
  POST     `/workflows/{id}/runs`          启动运行
  GET      `/runs/{id}`                    Run 详情
  GET      `/runs/{id}/events`             SSE 事件
  POST     `/runs/{id}/pause`              暂停
  POST     `/runs/{id}/resume`             恢复
  POST     `/runs/{id}/cancel`             取消
  GET      `/runs/{id}/nodes`              节点运行详情
  POST     `/runs/{id}/approvals`          提交审批
  GET      `/runs/{id}/checkpoints`        Checkpoint 列表
  POST     `/runs/{id}/restore`            从指定 Checkpoint 恢复
  POST     `/workflows/{id}/evaluations`   运行评估

------------------------------------------------------------------------

# 第十二章 Workflow 评估与优化

## 12.1 评价维度

  维度       指标
  ---------- -------------------------------------------------
  质量       Accuracy、Completeness、Factuality、User Rating
  效率       Latency、Throughput
  成本       Token、API Cost、CPU / Memory
  稳定性     Success Rate、Failure Rate
  协作       Agent / Tool 调用次数、重复调用率
  人工介入   Approval Rate、Intervention Rate
  可复现     Version Lock、Seed、Artifact Lineage

## 12.2 Benchmark

一个 Evaluation Suite 包含：

-   测试集版本；
-   输入样本；
-   预期结果或评分标准；
-   自动评估器；
-   人工评价表；
-   运行预算；
-   通过阈值。

## 12.3 版本比较

对比 Workflow V1 与 V2
时必须使用相同测试集、相同评分标准，并记录模型版本和参数差异。

平台输出：

-   质量变化；
-   成本变化；
-   延迟变化；
-   成功率变化；
-   失败案例；
-   适用边界。

## 12.4 优化策略

V1.0 只提供优化建议和候选版本，不自动修改生产 Workflow。候选方案可包括：

-   合并冗余 Agent；
-   减少不必要的模型调用；
-   调整并行度；
-   替换模型；
-   调整重试策略；
-   增加 Validator；
-   调整分支条件；
-   缓存确定性结果。

优化目标可能冲突，应展示 Pareto 权衡，而不是只给单一"最优"结论。

------------------------------------------------------------------------

# 第十三章 实施与验收

## 13.1 实施顺序

1.  Workflow Schema 和 Node / Edge Contract；
2.  Workflow Validator；
3.  Workflow Registry 和 Version；
4.  Scheduler 和通用 Node Runtime；
5.  Run State / Event / Checkpoint；
6.  Human Approval；
7.  Subworkflow；
8.  Workflow Studio；
9.  Debug / Evaluation；
10. 双领域端到端验收。

## 13.2 V1.0 验收

-   可创建和发布通用 Workflow；
-   不包含四个科研阶段硬编码；
-   支持
    Agent、Tool、Validator、Transform、Condition、Parallel、Join、Loop、Subworkflow、Human
    Approval；
-   节点 I/O Schema 可验证；
-   可执行顺序和并行流程；
-   支持条件和有界循环；
-   支持暂停、恢复、取消；
-   Checkpoint 能恢复；
-   节点事件可实时查看；
-   Workflow 版本固定依赖版本；
-   可通过画布创建和编辑；
-   支持 Debug；
-   可对两个 Workflow 版本进行评估比较。

**文档结束**
