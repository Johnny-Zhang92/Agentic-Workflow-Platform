# ARP-Lite V0.1

## 最小开发框架技术规范与 Starter Kit 目录设计

**项目全称：** Autonomous Research Platform -- Lite\
**文档版本：** V0.1\
**文档类型：** 技术规范 / Starter Kit 开发指南\
**适用对象：** 平台基础框架维护者、四个学生 Agent Team、课程验收人员\
**建议开发环境：** Python 3.12、Microsoft Agent Framework、uv、Git\
**建设原则：** 先跑通、可独立验收、易于集成、避免过度工程化

------------------------------------------------------------------------

## 0. 文档目的与使用方式

本文件定义 ARP-Lite V0.1
的最小技术架构、统一模块协议、运行机制、代码目录、开发约束和验收标准。

ARP-Lite 是课程项目使用的轻量级科研 Agent
开发框架，不是完整商业化科研平台。它的主要作用是：

1.  为学生提供统一、可运行的多智能体开发环境；
2.  让四个 Agent Team 能够独立开发、独立测试；
3.  通过统一接口把不同团队的模块接入同一个科研流程；
4.  支持模块内多 Agent 协作、工具调用、状态追踪；
5.  支持 Reject、Revision 和跨模块重新调度；
6.  使用统一 Benchmark 和测试脚本评价各团队系统的实际表现。

**本版不以建设完整 Web 平台、数据库集群或分布式 Agent 服务为目标。**

### 0.1 本版核心决策

  -----------------------------------------------------------------------
  项目                                V0.1 决策
  ----------------------------------- -----------------------------------
  Agent 框架                          Microsoft Agent Framework（MAF）

  Python                              3.12

  依赖管理                            uv + `uv.lock`

  多 Agent 工作流                     MAF Graph-based `WorkflowBuilder`

  模块公共接口                        Python Protocol + Pydantic

  平台级调度                          普通 Python Orchestrator

  项目状态                            JSON 快照 + JSONL 事件日志

  科研文件                            本地 Artifact Store

  模型接入                            统一 Model Gateway，首选
                                      MAF/OpenAI-compatible adapter

  实验运行                            教师提供的白名单 Benchmark Runner

  测试                                pytest + Mock Agent/Tool +
                                      少量真实模型测试

  运行入口                            Python CLI

  数据库                              不使用

  Web API / 前端                      不实现

  分布式队列                          不实现

  A2A / MCP                           不作为 V0.1 必做项

  完整持久化 Checkpoint               不作为平台级必做项；保留 MAF
                                      工作流内使用能力
  -----------------------------------------------------------------------

### 0.2 关键原则

-   **平台管流程，模块管专业任务，Agent 管具体工作。**
-   **MAF 管模块内部的 Agent 和 Workflow；Python Orchestrator
    管模块之间的科研阶段。**
-   模块之间传递结构化数据和 Artifact ID，不传递完整对话历史。
-   每个模块必须可以单独运行，不依赖其他学生团队的代码。
-   集成测试时，尚未完成的模块可以使用 Mock Module 替代。
-   所有科研结论必须有论文、代码、实验结果或其他可追溯证据。
-   模型生成的内容不能冒充真实检索结果、真实实验结果或真实引用。
-   V0.1 采用单机、单 Orchestrator 运行模型；不承诺多进程并发安全。

------------------------------------------------------------------------

# 1. 项目目标与需求边界

## 1.1 项目目标

ARP-Lite 面向四类科研任务：

  -------------------------------------------------------------------------------------------------
  Module ID         模块              主要输入                       主要输出
  ----------------- ----------------- ------------------------------ ------------------------------
  `IDEA`            Idea Intelligence 研究 Idea、研究背景            Idea 评估报告、优化后的
                                                                     Proposal

  `RESEARCH`        Research          已确认的 Idea / Proposal       Related
                    Execution                                        Work、Method、算法、实验结果

  `WRITING`         Scientific        科研材料包、数据、图表、文献   论文草稿、图表、引用清单
                    Writing                                          

  `REVIEW`          Peer Review       论文及支撑材料                 审稿报告、决定、Revision Tasks
  -------------------------------------------------------------------------------------------------

学生团队负责实现其中一个模块的内部 Agent
Team。教师提供公共底座、Benchmark、统一接口和验收工具。

## 1.2 V0.1 必须实现

1.  四个模块的统一注册机制；
2.  模块独立运行入口；
3.  模块输入输出 Schema；
4.  MAF Agent / Workflow 的使用规范；
5.  模块级运行记录；
6.  JSON/JSONL 状态和事件持久化；
7.  Artifact 文件存储和版本管理；
8.  模块级超时、异常捕获和有限重试；
9.  Review 决定解析；
10. Revision Task 创建和目标模块路由；
11. Mock Module 和端到端集成测试；
12. CLI 运行入口。

## 1.3 V0.1 不实现

以下功能明确不作为本阶段工作：

-   FastAPI、React 或其他 Web 前端；
-   PostgreSQL、Redis、Kafka；
-   多用户、复杂权限和多租户；
-   多机分布式 Agent；
-   A2A 服务发现与远程 Agent 部署；
-   完整 MCP 工具生态；
-   跨机器的长期 Workflow Checkpoint；
-   任意 Shell 命令执行；
-   自动化真实机器人训练；
-   自动投稿和期刊系统对接；
-   大规模 GPU 调度；
-   商业化 SLA 和高可用部署。

## 1.4 V0.1 的运行模式

必须支持两种运行模式。

### 模式 A：Standalone（模块独立运行）

学生只开发一个模块时，可以独立运行：

``` text
输入文件
   |
   v
Module Runner
   |
   v
Student Module
   |
   v
MAF Workflow
   |
   v
ModuleResult
   |
   v
Artifact Store + Run Log
```

Standalone 是学生模块验收的基本模式。

### 模式 B：Integrated Pipeline（平台集成运行）

四个模块接入后，由 Orchestrator 按科研阶段调度：

``` text
IDEA
  |
  v
人工确认 Idea / Proposal
  |
  v
RESEARCH
  |
  v
人工确认 Research Package
  |
  v
WRITING
  |
  v
REVIEW
  |
  +---- ACCEPT ----------> FINAL_CHECK
  |
  +---- REVISION --------> Revision Router
  |                           |
  |                           v
  |                     IDEA / RESEARCH / WRITING
  |                           |
  |                           v
  |                         RE-REVIEW
  |
  +---- REJECT ----------> HUMAN_DECISION
```

如果某个模块尚未完成，集成测试可以使用
`MockIdeaModule`、`MockResearchModule` 等替代实现。Mock
模块只能用于平台联调，不能代替学生模块的最终科研质量验收。

------------------------------------------------------------------------

# 2. 技术选型与依赖管理

## 2.1 技术栈

  ----------------------------------------------------------------------------
  层次                    技术                     用途
  ----------------------- ------------------------ ---------------------------
  语言                    Python 3.12              统一开发语言

  Agent Framework         Microsoft Agent          Agent、Workflow、工具调用
                          Framework                

  Workflow API            Graph-based              模块内部工作流
                          `WorkflowBuilder`        

  Schema                  Pydantic V2              输入输出验证

  配置                    TOML / YAML / `.env`     运行配置

  文件管理                Python pathlib + JSON    Artifact 管理

  状态管理                JSON + JSONL             项目状态和事件日志

  模型接入                MAF Provider /           DeepSeek、OpenAI 等
                          OpenAI-compatible client 

  CLI                     Python 模块入口；可选    运行与调试
                          Typer                    

  测试                    pytest、pytest-asyncio   自动化测试

  代码质量                Ruff                     Lint / Format

  依赖管理                uv                       安装和锁定依赖

  版本控制                Git                      团队开发和集成
  ----------------------------------------------------------------------------

## 2.2 MAF 版本策略

本规范以 **Microsoft Agent Framework Python 1.26.0**
作为依赖基线。项目初始化时必须从官方发布渠道确认该版本及所需 Provider
包可用，然后生成并提交 `uv.lock`。

建议优先使用官方标准包：

``` bash
uv add "agent-framework==1.26.0"
```

如果项目只需要核心能力，也可以采用官方推荐的选择性安装方式，但四个团队必须使用同一套锁定依赖，不能自行升级
MAF。

MAF 相关代码必须集中在 `arp_lite/runtime/maf_adapter.py` 和各模块的
Workflow 实现中。不要让平台的状态管理、Artifact Store 或 Orchestrator
依赖 MAF 内部对象。

> 版本更新规则：任何 MAF 版本升级都必须先由平台维护者在独立分支验证
> Agent 创建、Workflow 执行、事件读取和测试通过，再统一更新
> `pyproject.toml` 与 `uv.lock`。学生团队不得自行升级公共依赖。

## 2.3 初始化环境

``` bash
# 安装 uv 后
uv python install 3.12

# 创建项目
uv init autonomous-research-platform-lite
cd autonomous-research-platform-lite

# 添加依赖
uv add "agent-framework==1.26.0"
uv add "pydantic>=2,<3"
uv add "python-dotenv"

# 开发依赖
uv add --dev pytest pytest-asyncio ruff

# 锁定依赖
uv lock
```

如果某个 Provider 需要单独安装，按所选 MAF
发布版本的官方安装说明增加对应包，再重新锁定依赖。

## 2.4 环境变量

仓库只提交 `.env.example`，不提交真实 `.env`。

``` dotenv
# Model provider
MODEL_PROVIDER=deepseek
MODEL_NAME=your-model-name
MODEL_BASE_URL=https://api.deepseek.com
MODEL_API_KEY=replace-me

# Runtime
ARP_DATA_DIR=./data
ARP_LOG_DIR=./data/logs
ARP_ARTIFACT_DIR=./data/artifacts
ARP_STATE_DIR=./data/state

# Limits
ARP_DEFAULT_TIMEOUT_SECONDS=900
ARP_MAX_MODULE_RETRIES=1
ARP_MAX_REVISION_ROUNDS=2
ARP_MAX_AGENT_ITERATIONS=8
```

注意：

-   模型名称和 API 地址由运行配置决定，不写死在 Agent Prompt 中。
-   API Key 不得写入代码、Prompt、Artifact 或日志。
-   `.env` 必须加入 `.gitignore`。
-   真实模型调用需要设置预算、超时和最大输出长度。

------------------------------------------------------------------------

# 3. 总体架构

## 3.1 架构图

``` text
                   Researcher / CLI
                          |
                          v
                +-------------------+
                |   CLI / Runner    |
                +-------------------+
                          |
                          v
                +-------------------+
                | Research          |
                | Orchestrator      |
                +-------------------+
                    |           |
                    |           +----------------------+
                    v                                  v
             +-------------+                    +-------------+
             | Module      |                    | State       |
             | Registry    |                    | Tracker     |
             +-------------+                    +-------------+
                    |
          +---------+----------+----------+
          |         |          |          |
          v         v          v          v
       +------+ +--------+ +--------+ +--------+
       | IDEA | |RESEARCH| |WRITING | | REVIEW |
       +------+ +--------+ +--------+ +--------+
          |         |          |          |
          +---------+----------+----------+
                    |
                    v
             +-------------+
             | Module      |
             | Context     |
             +-------------+
              |    |    |
              v    v    v
           Model Tools Artifact
           Gateway Registry Store
              |
              v
        Microsoft Agent Framework
        Agent / Executor / Workflow
```

## 3.2 组件职责

  组件              职责                                    是否由教师提供
  ----------------- --------------------------------------- ----------------
  CLI               启动模块、启动 Pipeline、查看运行状态   是
  Orchestrator      跨模块调度、阶段控制、Revision 路由     是
  Module Registry   注册和发现模块                          是
  Module Contract   统一输入输出                            是
  Module Context    提供模型、工具、文件和事件服务          是
  Model Gateway     统一模型配置和客户端创建                是
  Artifact Store    文件保存、读取、哈希和版本              是
  State Tracker     Project、Run、Task 状态追踪             是
  Evaluator         公共接口和流程测试                      是
  四个 Agent Team   专业 Agent、Prompt、Workflow、工具      学生开发
  Benchmark         统一科研输入和参考结果                  教师提供

## 3.3 两级编排

### 模块内部：MAF Workflow

由学生团队设计和实现：

-   Sequential；
-   Concurrent / Fan-out / Fan-in；
-   Conditional Routing；
-   Group Chat；
-   Handoff；
-   Human-in-the-loop（如模块需要）。

每个模块至少使用两种有实际意义的协作机制，不能仅仅创建多个 Agent
然后串行调用。

### 平台级：Python Orchestrator

由教师提供，负责：

-   按顺序调用模块；
-   检查模块状态；
-   保存执行结果；
-   处理人工确认；
-   创建 Revision Task；
-   将 Revision Task 路由到指定模块；
-   控制最大修改轮数；
-   记录完整执行事件。

平台级编排不使用一个自由发挥的 Manager Agent
来决定所有阶段跳转。关键阶段迁移由 Python 规则控制。

------------------------------------------------------------------------

# 4. 统一模块接口

这是四个学生团队必须共同遵守的核心契约。

## 4.1 模块接口设计

每个模块提供一个 `module.py`，并实现以下 Protocol：

``` python
from typing import Protocol

class ResearchModule(Protocol):
    @property
    def manifest(self) -> "ModuleManifest":
        ...

    async def run(
        self,
        request: "ModuleRequest",
        context: "ModuleContext",
    ) -> "ModuleResult":
        ...
```

平台只依赖 `manifest` 和 `run()`，不依赖模块内部 Agent
的数量、名称、Prompt 或 Workflow 结构。

学生团队必须在 `run()` 内部使用 MAF 构建和执行自己的 Agent / Workflow。

## 4.2 ModuleManifest

``` python
from pydantic import BaseModel, Field

class ModuleManifest(BaseModel):
    module_id: str
    name: str
    version: str
    description: str

    contract_version: str = "0.1"
    capabilities: list[str] = Field(default_factory=list)

    default_timeout_seconds: int = 900
    enabled: bool = True
```

模块 ID 固定为：

``` text
IDEA
RESEARCH
WRITING
REVIEW
```

学生可以修改模块内部实现，但不能擅自修改公共模块 ID。

## 4.3 ArtifactRef

模块之间通过 Artifact Reference 传递文件：

``` python
from pydantic import BaseModel

class ArtifactRef(BaseModel):
    artifact_id: str
    project_id: str
    artifact_type: str
    filename: str

    version: int
    relative_path: str
    sha256: str
    media_type: str

    created_by_module: str
```

约束：

-   `relative_path` 必须是相对于 Artifact Store 根目录的安全路径。
-   不允许使用绝对路径或 `../` 路径穿越。
-   文件内容由 Artifact Store 管理。
-   同一 Artifact 不允许原地覆盖；修改后创建新版本或新 Artifact。
-   传递给下一个模块的是 `ArtifactRef`，不是任意本机路径。

## 4.4 ModuleRequest

``` python
from pydantic import BaseModel, Field
from typing import Any

class ModuleRequest(BaseModel):
    contract_version: str = "0.1"

    request_id: str
    project_id: str
    run_id: str

    module_id: str
    task_description: str

    input_artifacts: list[ArtifactRef] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)

    timeout_seconds: int = 900
    revision_round: int = 0
    parent_run_id: str | None = None
```

字段说明：

  字段               说明
  ------------------ --------------------------
  request_id         本次请求唯一 ID
  project_id         科研项目 ID
  run_id             本次模块执行 ID
  module_id          目标模块
  task_description   本次任务描述
  input_artifacts    输入材料
  parameters         模块参数
  timeout_seconds    执行超时
  revision_round     当前 Revision 轮次
  parent_run_id      触发本次执行的上一轮 Run

## 4.5 Finding

``` python
class Finding(BaseModel):
    finding_id: str
    category: str
    severity: str
    description: str

    evidence_artifact_ids: list[str] = Field(default_factory=list)
    confidence: float | None = None
    requires_action: bool = False
```

`severity` 建议使用：

``` text
info
warning
major
critical
```

Finding 应尽可能关联证据
Artifact。没有证据的判断必须明确标记为待验证或低置信度。

## 4.6 RevisionTask

``` python
class RevisionTask(BaseModel):
    task_id: str

    target_module: str
    issue_category: str
    priority: str

    description: str
    required_action: str
    acceptance_criteria: list[str]

    source_run_id: str
    source_artifact_ids: list[str] = Field(default_factory=list)

    max_attempts: int = 2
```

`target_module` 只能是：

``` text
IDEA
RESEARCH
WRITING
REVIEW
```

不允许 Agent 通过自由文本指定任意 Python 模块或任意执行命令。

## 4.7 ModuleResult

``` python
from enum import Enum

class ModuleStatus(str, Enum):
    COMPLETED = "completed"
    NEEDS_REVISION = "needs_revision"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ReviewDecision(str, Enum):
    ACCEPT = "accept"
    MINOR_REVISION = "minor_revision"
    MAJOR_REVISION = "major_revision"
    REJECT = "reject"


class ModuleResult(BaseModel):
    contract_version: str = "0.1"

    request_id: str
    project_id: str
    run_id: str
    module_id: str

    status: ModuleStatus

    output_artifacts: list[ArtifactRef] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    revision_tasks: list[RevisionTask] = Field(default_factory=list)

    review_decision: ReviewDecision | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""

    error_code: str | None = None
    error_message: str | None = None
```

状态使用规则：

  status           含义                       平台行为
  ---------------- -------------------------- ----------------------------
  completed        模块正常完成               保存结果，允许进入下一阶段
  needs_revision   需要实质性修改             检查 Revision Tasks 并路由
  blocked          缺少输入、权限或人工决定   暂停并提示原因
  failed           程序或工具执行失败         记录异常，按策略有限重试
  cancelled        用户或平台取消             终止本次 Run

Review Decision 与 Module Status 是两个不同维度。例如，审稿 Agent
可以返回 `status=needs_revision`、`review_decision=major_revision`。

## 4.8 ModuleContext

平台通过 `ModuleContext` 向模块提供公共服务：

``` python
from typing import Protocol, Any

class EventSink(Protocol):
    async def emit(
        self,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        ...


class ArtifactStore(Protocol):
    async def put_text(
        self,
        project_id: str,
        artifact_type: str,
        filename: str,
        content: str,
        created_by_module: str,
    ) -> ArtifactRef:
        ...

    async def get_text(self, artifact_id: str) -> str:
        ...

    async def get_path(self, artifact_id: str):
        ...


class ModuleContext(Protocol):
    artifacts: ArtifactStore
    events: EventSink
    models: Any
    tools: Any
    config: Any
```

模块不得自行创建第二套 Artifact Store、状态管理器或模型配置体系。

## 4.9 模块入口示例

``` python
class IdeaModule:

    manifest = ModuleManifest(
        module_id="IDEA",
        name="Idea Intelligence",
        version="0.1.0",
        description="科研 Idea 核查与优化",
        capabilities=[
            "literature_analysis",
            "novelty_assessment",
            "idea_optimization",
        ],
    )

    async def run(
        self,
        request: ModuleRequest,
        context: ModuleContext,
    ) -> ModuleResult:

        await context.events.emit(
            "module_started",
            {"module_id": self.manifest.module_id},
        )

        # 1. 构建 MAF Agent / Workflow
        # 2. 执行科研任务
        # 3. 将报告写入 Artifact Store
        # 4. 形成 Findings 和 Metrics
        # 5. 返回 ModuleResult

        raise NotImplementedError
```

上面的 `NotImplementedError` 是开发模板占位，学生必须替换为真实实现。

------------------------------------------------------------------------

# 5. MAF Workflow 开发规范

## 5.1 必须使用的框架能力

学生团队必须使用 Microsoft Agent Framework 实现模块内部的 Agent 或
Workflow。不能只用普通 Python 函数模拟多个 Agent，然后声称完成了 MAF
多智能体系统。

V0.1 统一使用 Graph-based `WorkflowBuilder` API。

常见模式：

  模式                   典型用途
  ---------------------- ------------------------------
  Sequential             文献整理后再进行创新性评估
  Concurrent / Fan-out   多个 Agent 并行检索或审稿
  Fan-in                 汇总多个 Agent 结果
  Conditional Routing    根据质量检查结果选择后续路径
  Group Chat             多 Agent 讨论和方案优化
  Handoff                将任务交给另一个专业 Agent
  Human-in-the-loop      等待教师或研究人员确认

## 5.2 Workflow 示例

以下示例展示两个 Executor 的顺序执行。实际项目应在锁定的 MAF
版本中运行并通过测试：

``` python
from typing_extensions import Never
from agent_framework import (
    Executor,
    WorkflowBuilder,
    WorkflowContext,
    handler,
)


class NormalizeExecutor(Executor):

    @handler
    async def process(
        self,
        text: str,
        ctx: WorkflowContext[str],
    ) -> None:
        await ctx.send_message(text.strip())


class OutputExecutor(Executor):

    @handler
    async def process(
        self,
        text: str,
        ctx: WorkflowContext[Never, str],
    ) -> None:
        await ctx.yield_output(text)


normalize = NormalizeExecutor(id="normalize")
output = OutputExecutor(id="output")

workflow = (
    WorkflowBuilder(start_executor=normalize)
    .add_edge(normalize, output)
    .build()
)

result = await workflow.run(" example research idea ")
```

该示例仅用于说明 API 结构。真实科研模块需要增加
Agent、工具、异常处理、事件和输出 Schema 验证。

## 5.3 Workflow 设计要求

每个模块必须提交一张 Workflow 图，并说明：

-   每个 Agent / Executor 的职责；
-   输入和输出类型；
-   哪些节点并行；
-   哪些节点有先后依赖；
-   条件分支是什么；
-   失败时如何处理；
-   如何终止；
-   哪些结果需要人工确认。

## 5.4 执行限制

必须设置：

-   最大 Agent 迭代次数；
-   最大 Group Chat 轮数；
-   模型请求超时；
-   工具调用超时；
-   模块总超时；
-   最大重试次数；
-   Token / 成本预算（如果 Provider 能提供用量信息）。

禁止无限循环和无限讨论。

------------------------------------------------------------------------

# 6. Model Gateway 与 Tool Registry

## 6.1 Model Gateway

学生模块不应在各处直接创建不同模型客户端。统一通过 `context.models`
获取模型能力。

建议接口：

``` python
class ModelGateway(Protocol):
    def get_chat_client(self, profile_name: str):
        ...
```

配置示例：

``` yaml
models:
  default:
    provider: deepseek
    model: your-model-name
    base_url: https://api.deepseek.com
    temperature: 0.2
    timeout_seconds: 120

  reviewer:
    provider: openai
    model: your-model-name
    temperature: 0.1
    timeout_seconds: 120
```

实际客户端由 `core/model_gateway.py` 创建。

DeepSeek 可以通过兼容 OpenAI API 的客户端接入，但必须逐项测试 Tool
Calling、结构化输出、超时和错误行为。不能假设不同模型的工具调用表现完全一致。

## 6.2 Tool Registry

工具必须显式注册。模块只能使用已授权的工具。

V0.1 工具类别：

-   文本和 Markdown 文件读取；
-   Artifact 读写；
-   教师提供的论文资料检索接口或本地论文库；
-   Benchmark 查询；
-   受控实验运行；
-   CSV 统计和绘图；
-   文献引用格式检查。

工具定义至少包含：

``` python
class ToolManifest(BaseModel):
    name: str
    description: str
    allowed_modules: list[str]
    read_only: bool = True
    timeout_seconds: int = 30
```

禁止默认向 Agent 暴露：

-   任意 Shell；
-   任意文件系统访问；
-   任意网络请求；
-   Docker Socket；
-   删除项目文件；
-   修改平台状态。

------------------------------------------------------------------------

# 7. Orchestrator 与模块注册

## 7.1 Module Registry

V0.1 使用显式 Python 注册，不做动态插件扫描和远程服务发现。

``` python
def build_module_registry():
    return {
        "IDEA": IdeaModule(),
        "RESEARCH": ResearchModule(),
        "WRITING": WritingModule(),
        "REVIEW": ReviewModule(),
    }
```

模块不存在或未启用时，Registry 必须返回明确错误，不能静默跳过。

## 7.2 ModuleRunner

ModuleRunner 负责执行单个模块：

``` python
class ModuleRunner:

    def __init__(self, registry, context_factory, state_tracker):
        self.registry = registry
        self.context_factory = context_factory
        self.state_tracker = state_tracker

    async def run(self, request: ModuleRequest) -> ModuleResult:
        module = self.registry.get(request.module_id)
        context = self.context_factory.create(request)

        # 1. 创建 Run 记录
        # 2. 更新状态为 RUNNING
        # 3. 调用 module.run()
        # 4. 验证 ModuleResult
        # 5. 保存 Artifact / Metrics / Events
        # 6. 更新 Run 状态
        # 7. 异常时记录 FAILED

        raise NotImplementedError
```

ModuleRunner 必须统一处理超时和异常。学生模块不能绕过 ModuleRunner
被平台直接调用。

## 7.3 Pipeline Orchestrator

平台级 Orchestrator 负责跨模块调度：

``` python
class ResearchOrchestrator:

    async def run_pipeline(self, project_id: str):
        idea = await self.run_module("IDEA", project_id)
        if idea.status != ModuleStatus.COMPLETED:
            return idea

        # V0.1：人工确认点
        await self.require_approval(
            project_id,
            stage="IDEA",
        )

        research = await self.run_module("RESEARCH", project_id)
        if research.status != ModuleStatus.COMPLETED:
            return research

        await self.require_approval(
            project_id,
            stage="RESEARCH",
        )

        writing = await self.run_module("WRITING", project_id)
        if writing.status != ModuleStatus.COMPLETED:
            return writing

        review = await self.run_module("REVIEW", project_id)
        return await self.handle_review_result(project_id, review)
```

以上是流程示意。正式代码必须实现状态检查、错误处理、人工审批记录、Revision
次数限制和恢复逻辑。

## 7.4 Standalone 调用

每个模块必须可以独立运行：

``` bash
uv run python -m arp_lite.cli run \
  --module IDEA \
  --input examples/idea_request.json
```

学生不能要求评测人员先启动其他三个模块。

## 7.5 集成 Pipeline

``` bash
uv run python -m arp_lite.cli pipeline \
  --project-id demo_qlearning_001 \
  --modules IDEA,RESEARCH,WRITING,REVIEW
```

Pipeline 支持指定 Mock 模块：

``` bash
uv run python -m arp_lite.cli pipeline \
  --project-id demo_qlearning_001 \
  --modules IDEA,RESEARCH,WRITING,REVIEW \
  --mock-modules WRITING,REVIEW
```

参数名称以最终 CLI 实现为准；以上命令定义的是预期用户体验。

------------------------------------------------------------------------

# 8. 状态管理与事件日志

## 8.1 为什么使用 JSON / JSONL

V0.1 采用本地文件实现轻量状态追踪：

-   JSON：保存项目和 Run 当前快照；
-   JSONL：追加保存状态变化和执行事件。

优点：

-   不需要部署数据库；
-   容易检查和调试；
-   可以随项目归档；
-   适合单机课程项目；
-   后续可迁移到 PostgreSQL。

## 8.2 目录布局

``` text
data/
├── projects/
│   └── {project_id}/
│       ├── project.json
│       ├── events.jsonl
│       ├── runs/
│       │   └── {run_id}.json
│       ├── tasks/
│       │   └── {task_id}.json
│       ├── approvals/
│       └── revisions/
├── artifacts/
└── logs/
```

## 8.3 Project 状态

``` text
CREATED
   |
   v
IDEA_RUNNING
   |
   v
WAITING_IDEA_APPROVAL
   |
   v
RESEARCH_RUNNING
   |
   v
WAITING_RESEARCH_APPROVAL
   |
   v
WRITING_RUNNING
   |
   v
REVIEW_RUNNING
   |
   +---- ACCEPT ------> COMPLETED
   |
   +---- REVISION ----> REVISION_PENDING
   |                         |
   |                         v
   |                    TARGET_MODULE
   |                         |
   |                         v
   |                      RE-REVIEW
   |
   +---- REJECT ------> HUMAN_DECISION
```

Standalone
模式下，项目可以直接进入指定模块的执行状态，不要求前置阶段都已完成。

## 8.4 ModuleRun 状态

``` text
PENDING
   |
   v
RUNNING
   |
   +---- COMPLETED
   +---- NEEDS_REVISION
   +---- BLOCKED
   +---- FAILED
   +---- CANCELLED
```

## 8.5 状态迁移

所有状态迁移通过 `StateTracker` 执行。Agent 不允许直接写入项目状态。

``` python
ALLOWED_TRANSITIONS = {
    "PENDING": {"RUNNING", "CANCELLED"},
    "RUNNING": {
        "COMPLETED",
        "NEEDS_REVISION",
        "BLOCKED",
        "FAILED",
        "CANCELLED",
    },
}
```

实际实现需要分别定义 Project、ModuleRun 和 RevisionTask 的状态迁移表。

## 8.6 事件格式

每条事件至少包含：

``` json
{
  "event_id": "evt_0001",
  "timestamp": "2026-12-09T08:00:00Z",
  "project_id": "project_001",
  "run_id": "run_001",
  "module_id": "IDEA",
  "agent_id": "novelty_auditor",
  "event_type": "agent_completed",
  "payload": {
    "status": "success"
  }
}
```

建议事件类型：

``` text
PROJECT_CREATED
MODULE_STARTED
AGENT_STARTED
AGENT_COMPLETED
TOOL_STARTED
TOOL_COMPLETED
ARTIFACT_CREATED
MODULE_COMPLETED
MODULE_FAILED
APPROVAL_REQUIRED
APPROVAL_GRANTED
APPROVAL_REJECTED
REVISION_CREATED
REVISION_ROUTED
REVISION_COMPLETED
PROJECT_COMPLETED
```

## 8.7 文件写入要求

-   JSON 快照采用临时文件写入后原子替换；
-   JSONL 采用追加模式；
-   单机 V0.1 同一 Project 同时只允许一个 Pipeline 写入；
-   每个 Run 使用唯一 ID；
-   发生异常时保留事件和失败信息；
-   不允许覆盖旧 Run 的历史记录。

V0.1 不承诺多个独立进程同时修改同一个项目的安全性。需要多 Worker
时，应迁移到数据库和任务队列。

## 8.8 恢复边界

V0.1 的平台级恢复以**阶段边界恢复**为主：

-   已完成模块：复用已保存的 ModuleResult；
-   尚未启动模块：正常启动；
-   正在运行时进程崩溃：标记为中断，检查已有 Artifact 后决定重跑；
-   已创建 Revision Task：恢复其待执行状态；
-   不自动重复已确认成功的实验任务。

MAF Workflow Checkpoint 可以在模块内部按需启用，但不是 ARP-Lite
平台级恢复的唯一依据。V0.1 不承诺跨版本 Checkpoint 兼容，也不承诺任意
Executor 中断后的 exactly-once 执行。

------------------------------------------------------------------------

# 9. Reject 与 Revision

## 9.1 Review Decision

``` python
class ReviewDecision(str, Enum):
    ACCEPT = "accept"
    MINOR_REVISION = "minor_revision"
    MAJOR_REVISION = "major_revision"
    REJECT = "reject"
```

## 9.2 路由规则

  问题类型                     目标模块
  ---------------------------- -------------------
  Idea 创新性不足              IDEA
  研究问题边界不清             IDEA
  Related Work 不充分          IDEA 或 RESEARCH
  Method 错误                  RESEARCH
  算法实现错误                 RESEARCH
  缺少 Baseline / Ablation     RESEARCH
  实验结论不受数据支持         RESEARCH
  论文结构和表达问题           WRITING
  图表与正文不一致             WRITING
  引用格式或引用信息错误       WRITING
  审稿人意见冲突               REVIEW 或人工仲裁
  研究方向需要终止或重新定位   HUMAN_DECISION

路由表由教师维护。Agent 可以提出建议，但最终目标模块必须经过规则校验。

## 9.3 Revision 流程

``` text
Review Module
     |
     v
ReviewDecision + Findings
     |
     v
RevisionTask Creation
     |
     v
Validate target_module
     |
     v
Revision Router
     |
     v
Target Module
     |
     v
New Artifact Version
     |
     v
Re-review
```

## 9.4 RevisionTask 必须包含

-   唯一 Task ID；
-   来源 Review Run；
-   问题类别；
-   严重程度；
-   目标模块；
-   修改要求；
-   验收条件；
-   关联论文或数据 Artifact；
-   最大尝试次数。

## 9.5 轮次限制

建议默认：

``` yaml
revision:
  max_rounds: 2
  max_task_attempts: 2
  stop_on_unresolved_critical: true
```

达到上限后停止自动循环，返回人工决策。

## 9.6 Reject 与 Revision 的区别

-   **Reject** 是审稿决策，表示当前稿件不应按现状通过。
-   **Revision** 是具体的修改任务及其执行过程。
-   **Retry** 是程序或工具失败后的技术重试，不代表科研内容被否定。

如果 Review 返回 `REJECT`，平台默认进入
`HUMAN_DECISION`，不自动无限重做整个科研项目。教师或研究者可以明确选择重新设计
Idea、重新开展实验或终止项目。

------------------------------------------------------------------------

# 10. Artifact Store 与科研材料管理

## 10.1 管理原则

所有科研材料通过 Artifact Store 读写。模块不直接在公共目录随意创建文件。

Artifact 类型至少包括：

``` text
IDEA_DOSSIER
RESEARCH_PROPOSAL
PAPER
RELATED_WORK
METHOD
SOURCE_CODE
EXPERIMENT_CONFIG
EXPERIMENT_LOG
RAW_DATA
RESULT_TABLE
FIGURE
MANUSCRIPT
REVIEW_REPORT
REVISION_REPORT
```

## 10.2 文件布局

``` text
data/artifacts/
└── {project_id}/
    └── {artifact_id}/
        ├── v1/
        │   └── artifact-file
        ├── v2/
        │   └── artifact-file
        └── metadata.json
```

也可以按 Artifact 类型增加便于阅读的目录层级，但 Artifact ID
必须保持唯一。

## 10.3 Artifact 元数据

``` json
{
  "artifact_id": "art_001",
  "project_id": "project_001",
  "artifact_type": "research_proposal",
  "filename": "proposal.md",
  "version": 1,
  "sha256": "sha256-value",
  "media_type": "text/markdown",
  "created_by_module": "IDEA",
  "created_by_run": "run_001",
  "parent_artifact_id": null,
  "created_at": "2026-12-09T08:00:00Z"
}
```

## 10.4 版本原则

-   原始输入材料不可修改；
-   新一轮修改生成新版本；
-   论文每次 Revision 生成新 Artifact；
-   实验结果保留原始数据；
-   图表必须能追溯到数据文件和绘图脚本；
-   引用必须能追溯到实际文献来源；
-   文件内容计算 SHA256，便于检测变化。

## 10.5 Claim-Evidence 追踪

科研论文中的关键结论应尽可能记录证据关系：

  Claim                  Evidence                 状态
  ---------------------- ------------------------ -----------------
  方法降低了过估计偏差   实验结果 CSV、统计脚本   已验证
  方法提升了策略回报     多随机种子实验数据       已验证 / 待验证
  方法具有更好的泛化性   跨设置实验               待验证

V0.1 只要求基本证据 ID 和 Artifact 关联，不要求实现完整知识图谱。

------------------------------------------------------------------------

# 11. Benchmark Runner 与实验执行

## 11.1 设计原则

ARP-Lite V0.1 不开放 Agent 任意执行 Shell 命令。

实验运行通过教师提供的 Benchmark Runner 和明确注册的算法入口完成。

这样可以让学生重点开发科研
Agent，而不是花时间处理操作系统、GPU、容器和任意命令执行问题。

## 11.2 Benchmark Runner 接口

``` python
class BenchmarkRunner(Protocol):

    def list_benchmarks(self) -> list[str]:
        ...

    async def run(
        self,
        benchmark_id: str,
        algorithm_id: str,
        config: dict,
        seeds: list[int],
    ) -> "ExperimentResult":
        ...
```

例如：

``` python
result = await benchmark_runner.run(
    benchmark_id="q_learning_maximization_bias",
    algorithm_id="double_q_learning",
    config={
        "num_actions": 8,
        "reward_noise_std": 1.0,
        "num_steps": 5000,
    },
    seeds=[0, 1, 2, 3, 4],
)
```

## 11.3 ExperimentResult

``` python
class ExperimentResult(BaseModel):
    experiment_id: str
    benchmark_id: str
    algorithm_id: str

    config: dict
    seeds: list[int]

    status: str
    output_artifacts: list[ArtifactRef]

    metrics: dict
    summary: str
    error_message: str | None = None
```

## 11.4 Q-learning 主案例

建议 Benchmark ID：

``` text
q_learning_maximization_bias
```

初始算法：

-   Q-learning；
-   Double Q-learning；
-   课程允许的扩展算法。

建议参数：

  参数               示例取值
  ------------------ --------------------
  num_actions        2、4、8、16
  reward_noise_std   0.1、0.5、1.0、2.0
  num_steps          1000、5000、10000
  seeds              0--4 或更多

建议指标：

-   Overestimation Bias；
-   Q-value RMSE；
-   Policy Return；
-   Variance；
-   Convergence Steps。

Benchmark 必须提供 Ground Truth
或明确的参考计算方式，并保留原始实验数据。

## 11.5 Baird's Counterexample

作为进阶 Benchmark，单独定义：

``` text
bairds_counterexample
```

它研究 Off-policy TD Prediction 在函数逼近条件下的发散问题，与
Q-learning 过估计不是同一个问题。

V0.1 可以预留目录，但不要求所有学生都实现。

## 11.6 执行安全边界

-   Agent 只能调用注册过的 Benchmark ID 和 Algorithm ID；
-   参数必须通过 Pydantic Schema 验证；
-   设置实验超时；
-   限制 CPU 和运行次数；
-   不允许把任意模型生成 Shell 命令直接传给宿主机；
-   新算法代码须先经过教师或维护者审核，再加入可执行白名单。

如果后续需要执行任意学生代码，应单独增加 Docker Sandbox；不能把普通
`subprocess` 误认为安全沙箱。

------------------------------------------------------------------------

# 12. 运行日志与监控

## 12.1 日志字段

每条日志至少包含：

``` text
timestamp
level
project_id
run_id
module_id
agent_id
event_type
message
duration_ms
```

如模型 Provider 能返回 Token 用量，还应记录：

``` text
prompt_tokens
completion_tokens
total_tokens
model_name
provider
```

不要把 API Key、完整敏感 Prompt 或未授权文件内容写入日志。

## 12.2 运行目录

``` text
data/logs/
└── {project_id}/
    └── {run_id}.jsonl
```

## 12.3 最小可观测性要求

评测人员必须能够回答：

-   项目是否启动；
-   当前运行哪个模块；
-   当前运行哪个 Agent；
-   哪些工具被调用；
-   生成了哪些 Artifact；
-   执行是否成功；
-   消耗了多少时间和 Token（若可获得）；
-   是否发生 Revision；
-   Revision 被路由到了哪个模块；
-   最终项目状态是什么。

V0.1 不要求部署 Grafana、Prometheus 或独立 Trace 平台。

------------------------------------------------------------------------

# 13. Starter Kit 目录结构

## 13.1 推荐仓库结构

``` text
autonomous-research-platform-lite/
│
├── README.md
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
│
├── configs/
│   ├── default.yaml
│   ├── models.yaml
│   └── revision_rules.yaml
│
├── src/
│   └── arp_lite/
│       ├── __init__.py
│       ├── cli.py
│       │
│       ├── core/
│       │   ├── __init__.py
│       │   ├── contracts.py
│       │   ├── module.py
│       │   ├── context.py
│       │   ├── events.py
│       │   └── exceptions.py
│       │
│       ├── runtime/
│       │   ├── __init__.py
│       │   ├── maf_adapter.py
│       │   ├── model_gateway.py
│       │   ├── tool_registry.py
│       │   └── module_runner.py
│       │
│       ├── orchestration/
│       │   ├── __init__.py
│       │   ├── orchestrator.py
│       │   ├── module_registry.py
│       │   ├── state_machine.py
│       │   ├── revision_router.py
│       │   └── approval.py
│       │
│       ├── storage/
│       │   ├── __init__.py
│       │   ├── artifact_store.py
│       │   ├── state_store.py
│       │   └── event_store.py
│       │
│       ├── benchmarks/
│       │   ├── __init__.py
│       │   ├── base.py
│       │   ├── registry.py
│       │   └── q_learning/
│       │       ├── __init__.py
│       │       ├── environment.py
│       │       ├── algorithms.py
│       │       ├── runner.py
│       │       └── metrics.py
│       │
│       └── evaluation/
│           ├── __init__.py
│           ├── contract_validator.py
│           ├── module_evaluator.py
│           └── pipeline_evaluator.py
│
├── modules/
│   ├── idea/
│   │   ├── module.py
│   │   ├── manifest.yaml
│   │   ├── agents/
│   │   ├── workflows/
│   │   ├── prompts/
│   │   ├── tools/
│   │   └── tests/
│   │
│   ├── research/
│   │   ├── module.py
│   │   ├── manifest.yaml
│   │   ├── agents/
│   │   ├── workflows/
│   │   ├── prompts/
│   │   ├── tools/
│   │   └── tests/
│   │
│   ├── writing/
│   │   ├── module.py
│   │   ├── manifest.yaml
│   │   ├── agents/
│   │   ├── workflows/
│   │   ├── prompts/
│   │   ├── tools/
│   │   └── tests/
│   │
│   └── review/
│       ├── module.py
│       ├── manifest.yaml
│       ├── agents/
│       ├── workflows/
│       ├── prompts/
│       ├── tools/
│       └── tests/
│
├── examples/
│   ├── idea_request.json
│   ├── research_request.json
│   ├── writing_request.json
│   └── review_request.json
│
├── benchmarks/
│   └── q_learning/
│       ├── README.md
│       ├── configs/
│       ├── reference_results/
│       └── fixtures/
│
├── data/
│   ├── artifacts/
│   ├── state/
│   └── logs/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   └── e2e/
│
└── scripts/
    ├── setup.sh
    ├── run_demo.sh
    └── run_tests.sh
```

## 13.2 目录职责

  目录                           维护者        说明
  ------------------------------ ------------- --------------------------
  `src/arp_lite/core`            教师          公共数据协议和基础抽象
  `src/arp_lite/runtime`         教师          MAF、模型和工具适配
  `src/arp_lite/orchestration`   教师          总调度和 Revision
  `src/arp_lite/storage`         教师          JSON 状态和 Artifact
  `src/arp_lite/benchmarks`      教师          统一 Benchmark 执行器
  `src/arp_lite/evaluation`      教师          公共验收
  `modules/idea`                 学生 A        Idea Agent Team
  `modules/research`             学生 B        Research Agent Team
  `modules/writing`              学生 C        Writing Agent Team
  `modules/review`               学生 D        Review Agent Team
  `examples`                     教师          模块输入样例
  `benchmarks`                   教师          研究案例和参考结果
  `tests`                        教师 + 学生   自动化测试
  `data`                         运行时        不提交真实运行数据到 Git

## 13.3 学生允许修改的范围

学生团队主要修改：

``` text
modules/{team}/
```

可以提交：

-   Agent 定义；
-   Prompt；
-   Workflow；
-   模块专用工具；
-   模块测试；
-   模块配置；
-   `module.py`。

未经教师批准，不得修改：

``` text
src/arp_lite/core/contracts.py
src/arp_lite/core/context.py
src/arp_lite/runtime/
src/arp_lite/orchestration/
src/arp_lite/storage/
src/arp_lite/evaluation/
pyproject.toml
uv.lock
```

如果确实需要修改公共接口，必须先提出变更申请，并同步更新所有模块和
Contract Tests。

------------------------------------------------------------------------

# 14. 测试与验收标准

## 14.1 测试分层

  测试层级           内容                             是否需要真实 LLM
  ------------------ -------------------------------- ---------------------
  Unit Test          Schema、状态机、路由、Artifact   否
  Contract Test      模块输入输出符合协议             否
  Workflow Test      MAF 工作流结构和执行             可使用 Mock
  Integration Test   模块与平台连接                   可使用 Mock
  Real Model Test    真实模型调用                     是
  Benchmark Test     科研实验结果                     不一定需要 LLM
  E2E Test           四模块完整闭环                   Mock + 少量真实模型

## 14.2 公共验收测试

  编号   测试            预期结果
  ------ --------------- ----------------------------------
  C001   模块注册        四个模块均可发现
  C002   模块独立调用    每个模块可独立执行
  C003   非法输入        Pydantic 拒绝非法请求
  C004   非法输出        ModuleRunner 拒绝非法结果
  C005   Artifact 创建   文件、元数据和 SHA256 正确
  C006   Artifact 版本   新版本不覆盖旧版本
  C007   运行事件        每次执行均有 Run Log
  C008   模块超时        正确终止并记录失败
  C009   模块异常        异常不会导致整个进程无记录退出
  C010   Revision 创建   Review 问题生成 RevisionTask
  C011   Revision 路由   Task 被发送到指定模块
  C012   路由校验        非法 target_module 被拒绝
  C013   最大轮数        达到上限后停止自动循环
  C014   Mock Pipeline   四模块 Mock 可完成集成流程
  C015   中断恢复        已完成阶段可复用，不盲目重复执行
  C016   Benchmark       可调用白名单算法并保存结果

## 14.3 模块专项验收

### IDEA

-   输入 Idea 后能够生成结构化评估；
-   检索结果和引用来源可追溯；
-   能区分已有研究、研究空白和待验证判断；
-   能够给出反对意见；
-   能够根据反对意见修改 Idea；
-   能识别创新性不足的案例，而不是始终给出肯定结论。

### RESEARCH

-   能够生成明确的研究任务拆解；
-   Method 和算法描述可检查；
-   能调用 Benchmark Runner；
-   能运行至少一个基线算法；
-   能保存实验配置、随机种子和结果；
-   能基于实验结果提出下一轮修改；
-   不得虚构实验结果。

### WRITING

-   能够读取给定科研材料；
-   能生成结构化论文；
-   关键论断能够关联证据；
-   图表与数据一致；
-   引用可追溯；
-   不能编造不存在的论文和 DOI。

### REVIEW

-   多个审稿 Agent 能够独立给出意见；
-   主审能够汇总分歧；
-   能发现教师预设的关键缺陷；
-   能输出 Accept / Minor / Major / Reject；
-   Reject / Major Revision 能产生结构化 Revision Tasks；
-   Revision 能路由到正确模块；
-   复审能够检查修改结果，而不是只生成新的审稿文字。

## 14.4 评价指标

平台框架的性能与科研模块的质量应分别评价。

**平台工程指标：**

-   模块注册成功率；
-   Contract Validation 通过率；
-   Workflow 完成率；
-   Revision 路由正确率；
-   Artifact 完整率；
-   中断恢复成功率；
-   重复执行率；
-   平均运行时间。

**科研模块质量指标：**

  ----------------------------------------------------------------------------------------
  模块                                建议指标
  ----------------------------------- ----------------------------------------------------
  IDEA                                文献覆盖率、创新性判断准确率、证据可靠性、优化质量

  RESEARCH                            算法正确性、实验设计合理性、可复现性、结果分析质量

  WRITING                             事实准确率、引用正确率、图表一致性、结构完整性

  REVIEW                              缺陷识别 Precision / Recall、决策准确率、Revision
                                      路由准确率
  ----------------------------------------------------------------------------------------

不能只用 LLM Judge 评价系统。必须结合 Ground
Truth、固定测试集、人工抽查和真实执行结果。

------------------------------------------------------------------------

# 15. 开发计划与时间估算

以下是建议工期，按一名熟悉 Python
的开发者估算；具体时间取决于模型接入、MAF API
熟悉程度和已有代码复用情况。

  阶段   内容                                         估算工作日
  ------ ------------------------------------------ ------------
  P0     Python 环境、MAF、模型接入验证                   0.5--1
  P1     Pydantic Contract、Module Interface                 0.5
  P2     Artifact Store、State Tracker、Event Log         0.5--1
  P3     Module Registry、Runner、Orchestrator            0.5--1
  P4     Revision Router、Mock Modules                    0.5--1
  P5     Q-learning Benchmark Runner 接入                   1--2
  P6     Contract / Integration / E2E 测试                  1--2

建议先完成一个可运行的最小
Demo，再逐步增加功能。不要在第一天就实现全部组件。

## 15.1 P0：技术验证

必须验证：

1.  Python 3.12 环境能够安装锁定版本的 MAF；
2.  MAF 能创建 Agent；
3.  MAF Graph Workflow 能运行；
4.  至少两个 Executor 能完成消息传递；
5.  模型 Provider 能正常返回结果；
6.  Tool Calling 能够完成一次真实工具调用；
7.  Mock 模型能够支持离线测试。

**P0 未通过，不要开始四个模块的正式开发。**

## 15.2 P1：最小公共底座

完成：

-   Contracts；
-   Module Protocol；
-   ModuleContext；
-   ModuleRegistry；
-   ModuleRunner；
-   StateTracker；
-   ArtifactStore；
-   EventSink。

验收：一个 Demo Module 能够独立运行并保存结果。

## 15.3 P2：科研闭环

完成：

-   Orchestrator；
-   四个 Mock Module；
-   Revision Router；
-   Revision Task；
-   最大迭代次数；
-   端到端测试。

验收：Review 可以触发 Research 重新执行，再进入 Writing 和 Review。

## 15.4 P3：学生开发

-   发放 Starter Kit；
-   四组分别开发模块；
-   每组先通过 Standalone；
-   再通过 Contract Tests；
-   最后统一集成。

------------------------------------------------------------------------

# 16. 开发规范与 Git 协作

## 16.1 分支策略

建议：

``` text
main
  |
  +-- platform/core
  |
  +-- team/idea
  |
  +-- team/research
  |
  +-- team/writing
  |
  +-- team/review
```

每个学生团队只在自己的模块目录内开发。

公共底座变更必须经过教师或平台维护者审核。

## 16.2 提交要求

每次提交应包含：

-   代码变更；
-   对应测试；
-   README 或必要说明；
-   Prompt / Workflow 版本；
-   已知问题。

禁止只提交一个无法复现的运行截图或聊天记录。

## 16.3 代码质量

运行：

``` bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

提交前必须通过对应模块测试。

## 16.4 模块版本

每个模块在 `manifest.yaml` 中记录版本：

``` yaml
module_id: RESEARCH
name: Research Execution
version: 0.1.0
contract_version: 0.1
description: Research planning and experiment execution
```

模块内部可以独立升级，但公共 Contract 版本必须保持兼容。

------------------------------------------------------------------------

# 17. 验收里程碑

## M0：环境通过

-   [ ] Python 3.12 可用
-   [ ] MAF 安装成功
-   [ ] 模型连接成功
-   [ ] Mock 模型可运行
-   [ ] MAF Workflow 示例通过

## M1：单模块运行

-   [ ] Module Protocol 已定义
-   [ ] Pydantic Contract 已定义
-   [ ] ModuleRegistry 已实现
-   [ ] ModuleRunner 已实现
-   [ ] Demo Module 可以独立执行
-   [ ] Artifact 可以保存
-   [ ] Run Log 可以追踪

## M2：四模块集成

-   [ ] 四个模块均可注册
-   [ ] 四个模块均通过 Contract Tests
-   [ ] Mock Pipeline 可以完成
-   [ ] Project 状态正确
-   [ ] Artifact 在模块间正确传递

## M3：Revision 闭环

-   [ ] Review 能返回 Major Revision
-   [ ] RevisionTask 能创建
-   [ ] RevisionRouter 能路由
-   [ ] 目标模块能重新执行
-   [ ] 新 Artifact 版本能生成
-   [ ] 能重新进入 Review
-   [ ] 超过最大轮次能停止

## M4：科研 Benchmark

-   [ ] Q-learning Benchmark 可运行
-   [ ] Baseline 可复现
-   [ ] Ground Truth 可计算或查询
-   [ ] 多随机种子实验可运行
-   [ ] 实验结果可以保存
-   [ ] 结果分析可以追溯原始数据

------------------------------------------------------------------------

# 18. 后续扩展路线

V0.1 完成后，再按实际需求扩展：

  -----------------------------------------------------------------------------------------
  版本                    扩展内容                         触发条件
  ----------------------- -------------------------------- --------------------------------
  V0.2                    MAF Checkpoint 持久化、CLI       模块内部任务耗时明显增加
                          体验完善                         

  V0.3                    Docker Sandbox                   需要执行未预先注册的学生代码

  V0.4                    FastAPI + PostgreSQL             多用户、多人并行和长期项目管理

  V0.5                    React Research Workspace         需要可视化展示和人工审批界面

  V1.0                    完整科研平台                     四模块稳定集成并有实际使用需求

  V2.0                    A2A、MCP、分布式执行、长期记忆   多团队、跨机器和外部工具协作
  -----------------------------------------------------------------------------------------

不要为了"架构完整"提前实现暂时没有实际需求的基础设施。

------------------------------------------------------------------------

# 19. 官方技术资料

以下资料用于开发时核对 API 和版本行为：

1.  [Microsoft Agent Framework Python
    README](https://github.com/microsoft/agent-framework/blob/main/python/README.md)
2.  [Microsoft Agent Framework
    GitHub](https://github.com/microsoft/agent-framework)
3.  [Workflow
    Concepts](https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/?pivots=programming-language-python)
4.  [Workflow Builder and
    Execution](https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/builder-and-execution?pivots=programming-language-python)
5.  [Workflow
    Checkpoints](https://learn.microsoft.com/en-us/agent-framework/user-guide/workflows/checkpoints?pivots=programming-language-python)
6.  [Pydantic Documentation](https://docs.pydantic.dev/)
7.  [uv Documentation](https://docs.astral.sh/uv/)
8.  [pytest Documentation](https://docs.pytest.org/)

------------------------------------------------------------------------

# 20. 最终实施原则

ARP-Lite V0.1
的核心不是做一个功能齐全的平台，而是提供一个**统一、轻量、可运行、可评价、可集成的多智能体科研开发框架**。

最终必须实现：

1.  学生可以独立开发一个科研 Agent Team；
2.  模块内部确实使用 MAF 实现多 Agent 协作；
3.  模块通过统一接口输入和输出；
4.  模块可以独立运行和测试；
5.  平台可以调度四个模块；
6.  模块执行过程有状态和日志；
7.  Review 的 Reject / Revision 能触发真实的重新分工；
8.  科研材料和实验结果可追溯；
9.  Q-learning Benchmark 能够快速、可重复地运行；
10. 四个模块能够通过 Mock 和真实实现逐步完成集成。

**开发优先级始终是：先跑通一个模块，再跑通四个 Mock
模块，最后接入四个学生团队的真实 Agent Team。**

这能最大限度降低平台开发时间，让课程主要精力集中在多智能体科研系统的设计、实现和评价上。
