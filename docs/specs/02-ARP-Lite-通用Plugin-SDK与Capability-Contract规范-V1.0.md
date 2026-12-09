# ARP-Lite 通用 Plugin SDK 与 Capability Contract 规范 V1.0

**文档类型：** 插件开发接口与运行契约规范\
**版本：** V1.0\
**适用平台：** ARP-Lite Agentic Workflow Platform V2.0\
**首选开发语言：** Python 3.11+\
**首选 Agent Runtime：** Microsoft Agent Framework Adapter\
**契约原则：** 平台定义稳定契约，插件实现专业能力，运行时通过隔离 Worker
调用

------------------------------------------------------------------------

# 第一章 目标与设计原则

## 1.1 目标

本规范定义任何用户或学生小组如何开发一个可以被 ARP-Lite
安装、发现、测试、调用、替换和升级的插件包。

插件不应依赖平台内部 Python
类、数据库表或其他插件的私有代码。平台只依赖公开 Manifest、Capability
Contract 和 Worker Protocol。

## 1.2 设计原则

1.  **Package / Capability 分离：** Plugin Package
    是安装单位，Capability 是工作流调用单位。
2.  **Contract First：** 先定义输入输出 Schema，再实现代码。
3.  **Runtime Agnostic：** 插件契约不直接继承 MAF 内部类。
4.  **Process Isolation：** 用户插件不在 FastAPI 主进程执行。
5.  **Version Pinned：** 每次运行固定实际使用的插件和能力版本。
6.  **Least Privilege：** 权限按 Capability 声明并由平台审批。
7.  **Observable:** 所有调用都产生结构化事件。
8.  **Idempotent Where Possible：** 对外部副作用声明幂等策略。
9.  **No Hidden Coupling：**
    不直接访问其他插件数据库、内部对象或私有路径。

------------------------------------------------------------------------

# 第二章 Plugin Package 规范

## 2.1 插件包身份

每个插件包必须具有稳定 `plugin_id`，建议使用反向域名或命名空间形式：

``` text
org.example.research-assistant
user.<account>.document-tools
edu.course.idea-research
```

`plugin_id` 一经发布不得随意更改。显示名称可以修改。

## 2.2 插件包目录

``` text
my-plugin/
├── plugin.yaml
├── README.md
├── CHANGELOG.md
├── pyproject.toml
├── requirements.lock
├── src/
│   └── my_plugin/
│       ├── __init__.py
│       ├── entrypoint.py
│       ├── capabilities/
│       │   ├── agents/
│       │   ├── tools/
│       │   ├── validators/
│       │   └── workflows/
│       ├── skills/
│       ├── connectors/
│       ├── schemas/
│       └── runtime/
├── ui/
│   └── contribution.yaml
├── tests/
│   ├── test_manifest.py
│   ├── test_capabilities.py
│   ├── test_contract.py
│   ├── test_security.py
│   └── test_evaluation.py
├── examples/
│   └── sample_input.json
└── dist/
```

目录允许按语言和团队风格调整，但 `plugin.yaml`、入口、Schema、README
和测试必须存在。

## 2.3 Plugin Bundle

V1.0 支持两种交付形态：

-   **Development Directory：** 开发阶段的本地插件目录；
-   **Plugin Bundle（`.awp`）：** 可导入平台的打包文件。

`.awp` 本质为 ZIP 容器，至少包含：

``` text
bundle/
├── plugin.yaml
├── dist/
│   └── plugin.whl
├── requirements.lock
├── ui/
│   └── contribution.yaml
├── checksums.sha256
└── README.md
```

V1.0 不要求公开签名市场，但必须生成 SHA-256
完整性清单。未来社区分发时增加签名、来源证明和发布者身份。

------------------------------------------------------------------------

# 第三章 Manifest V1.0

## 3.1 示例

``` yaml
manifest_version: "1.0"
plugin_id: "edu.course.research-assistant"
display_name: "Research Assistant"
version: "1.0.0"
description: "A multi-agent research capability package."
publisher: "course-team"
license: "MIT"

runtime:
  language: "python"
  python: ">=3.11,<3.14"
  worker_protocol: "awp-worker/1.0"
  entrypoint: "my_plugin.entrypoint:create_worker"

dependencies:
  python:
    - "agent-framework>=1.0,<2.0"
  plugins: []

capabilities:
  - capability_id: "research.literature.search"
    type: "agent"
    version: "1.0.0"
    entrypoint: "my_plugin.capabilities.agents.search:create"
    input_schema: "schemas/search_input.json"
    output_schema: "schemas/search_output.json"
    permissions:
      - "model.invoke"
      - "network.domain:approved-literature-source"
    resources:
      timeout_seconds: 180
      memory_mb: 1024
      cpu: 1

  - capability_id: "research.citation.verify"
    type: "tool"
    version: "1.0.0"
    entrypoint: "my_plugin.capabilities.tools.citation:verify"
    input_schema: "schemas/citation_input.json"
    output_schema: "schemas/citation_output.json"
    permissions:
      - "network.domain:approved-metadata-source"
    idempotency: "required"

ui:
  contribution: "ui/contribution.yaml"

security:
  network_policy: "deny_by_default"
  filesystem_policy: "workspace_scoped"
```

## 3.2 Manifest 必填字段

  字段                 含义
  -------------------- ------------------------
  `manifest_version`   Manifest Schema 版本
  `plugin_id`          插件唯一 ID
  `display_name`       显示名称
  `version`            插件包 SemVer 版本
  `description`        插件说明
  `runtime`            运行时语言、版本和入口
  `dependencies`       运行依赖
  `capabilities`       暴露能力列表
  `ui`                 声明式界面贡献
  `security`           默认安全策略

每个 Capability 必须声明 ID、类型、版本、入口、输入输出 Schema
和权限。Tool 还必须声明副作用和幂等性。

## 3.3 Capability ID 与版本

Capability ID 在平台内全局唯一。版本遵循 SemVer：

-   MAJOR：不兼容输入输出或语义变化；
-   MINOR：向后兼容新增能力；
-   PATCH：兼容性修复。

Workflow 发布时应固定 Capability 版本或版本范围，并在 Run
启动时解析成精确版本。

------------------------------------------------------------------------

# 第四章 Capability 类型与执行语义

## 4.1 Agent

Agent 是由模型驱动的推理执行单元。必须声明：

-   `agent_id`；
-   目标和职责；
-   输入输出 Schema；
-   模型配置引用；
-   可用 Tools；
-   可加载 Skills；
-   最大轮次 / Token / 时间预算；
-   结束条件；
-   失败策略。

Agent 可以由 MAF、OpenAI SDK、DeepSeek SDK 或其他适配器实现。平台不要求
Agent 类继承某个框架类。

## 4.2 Tool

Tool 是明确输入输出的函数、API 操作或外部动作。必须声明：

-   参数 Schema；
-   返回 Schema；
-   超时；
-   是否有副作用；
-   是否幂等；
-   网络 / Secret 权限；
-   是否需要人工审批；
-   错误码。

Tool
应优先采用确定性实现。能用普通函数完成的任务，不应为了多智能体数量而包装成
Agent。

## 4.3 Skill

Skill 是可复用的知识和行为规范，可以包含：

-   `SKILL.md`；
-   示例；
-   模板；
-   规则；
-   引用资料；
-   可选资源文件。

Skill 默认由 Agent 加载，不独立调度。若需要直接作为 Workflow
节点，必须额外声明 executable entrypoint 和输入输出 Schema。

## 4.4 Connector

Connector 负责与外部系统建立受控连接，例如
GitHub、数据库、文件系统、邮件和企业 API。

Connector 本身不向 Agent 暴露任意权限，而是注册一个或多个
Tool。凭据由平台 Secret Store 管理，插件只获得 Secret Reference
的短期授权。

## 4.5 Validator

Validator 对输入、输出或 Artifact
执行质量检查，可以是规则程序、统计检查或受约束的模型辅助审查。

建议标准结果：

``` json
{
  "status": "PASS",
  "score": 0.94,
  "issues": [],
  "evidence_refs": [],
  "summary": "All required checks passed."
}
```

`status` 取 `PASS`、`FAIL`、`NEEDS_REVIEW`。Validator
必须说明检查范围和未检查范围。

## 4.6 Workflow Capability

插件可以暴露一个完整的复合 Workflow，作为其他 Workflow
的子流程使用。必须声明输入输出 Schema、版本、内部 Capability
依赖和资源预算。

------------------------------------------------------------------------

# 第五章 统一调用契约

## 5.1 Python Protocol

平台 SDK 提供稳定 Protocol。以下为概念接口，实际类型以 SDK
发布版本为准：

``` python
from typing import Protocol, Any

class CapabilityExecutor(Protocol):
    async def invoke(
        self,
        request: "CapabilityRequest",
        context: "ExecutionContext",
    ) -> "CapabilityResult":
        ...

class PluginWorker(Protocol):
    async def health(self) -> "HealthStatus":
        ...

    async def list_capabilities(self) -> list["CapabilityDescriptor"]:
        ...

    async def invoke(
        self,
        request: "CapabilityRequest",
    ) -> "CapabilityResult":
        ...

    async def cancel(self, invocation_id: str) -> None:
        ...
```

## 5.2 CapabilityRequest

``` python
class CapabilityRequest(BaseModel):
    invocation_id: str
    trace_id: str
    workspace_id: str
    project_id: str | None = None
    workflow_run_id: str
    node_run_id: str
    capability_id: str
    capability_version: str
    input: dict
    input_artifacts: list["ArtifactRef"] = []
    config: dict = {}
    deadline_at: datetime | None = None
    idempotency_key: str | None = None
```

## 5.3 CapabilityResult

``` python
class CapabilityResult(BaseModel):
    invocation_id: str
    status: Literal[
        "SUCCEEDED", "FAILED", "CANCELLED",
        "WAITING_APPROVAL", "NEEDS_INPUT"
    ]
    output: dict = {}
    artifacts: list["ArtifactRef"] = []
    metrics: dict = {}
    warnings: list[str] = []
    error: "CapabilityError | None" = None
```

大文件不允许放进 `output`；使用 ArtifactRef。

## 5.4 ArtifactRef

``` python
class ArtifactRef(BaseModel):
    artifact_id: str
    artifact_type: str
    version: int
    uri: str
    content_hash: str
    schema_version: str | None = None
    parent_artifact_ids: list[str] = []
```

## 5.5 ExecutionContext

平台向 Worker 注入最小化上下文：

``` python
class ExecutionContext(BaseModel):
    trace_id: str
    run_id: str
    node_run_id: str
    granted_permissions: list[str]
    model_profile_ref: str | None = None
    secret_refs: list[str] = []
    artifact_service_url: str
    event_service_url: str
    cancellation_token_ref: str
    resource_limits: dict
```

Worker 不得直接获得平台数据库连接字符串或其他插件的内部对象。

------------------------------------------------------------------------

# 第六章 Worker Protocol

## 6.1 通信方式

V1.0 使用内部 HTTP + JSON，便于 Python
Worker、容器隔离和跨进程调试。后续可增加 gRPC，不改变 Capability
Contract。

## 6.2 最小接口

  Method   Endpoint                        用途
  -------- ------------------------------- -----------------
  GET      `/health`                       Worker 健康检查
  GET      `/v1/capabilities`              返回已加载能力
  POST     `/v1/invocations`               调用 Capability
  GET      `/v1/invocations/{id}`          查询调用状态
  POST     `/v1/invocations/{id}/cancel`   取消调用

长时间任务通过事件服务发布进度；API 返回 invocation ID 和状态。Worker
不应长时间占用同步 HTTP 连接。

## 6.3 事件

标准事件包括：

-   `capability.invocation.started`
-   `capability.invocation.progress`
-   `capability.invocation.completed`
-   `capability.invocation.failed`
-   `agent.started`
-   `agent.completed`
-   `tool.started`
-   `tool.completed`
-   `artifact.created`
-   `approval.required`

事件必须携带 `trace_id`、`run_id`、`node_run_id` 和 `invocation_id`。

------------------------------------------------------------------------

# 第七章 MAF Runtime Adapter

## 7.1 适配原则

MAF 是首选 Agent Runtime，但不得进入公共 Plugin Contract。

建议实现：

``` text
core/runtime_adapters/
├── base.py
├── maf/
│   ├── agent_adapter.py
│   ├── workflow_adapter.py
│   ├── tool_adapter.py
│   └── checkpoint_adapter.py
└── openai_compatible/
    └── agent_adapter.py
```

平台的 `AgentCapability` 只声明通用 Agent 配置。MAF Adapter
负责将其转换为 MAF Agent / Workflow 对象。

## 7.2 使用边界

-   MAF Agent：实现 Agent Capability；
-   MAF Graph Workflow：实现插件内部多 Agent 协作；
-   MAF Tool：适配平台 Tool Contract；
-   MAF Events：映射为平台 Event；
-   MAF Checkpoint：作为 Agent 节点内部恢复状态；
-   平台 Checkpoint：负责跨插件和跨 Worker 的完整业务恢复。

MAF 版本必须固定在依赖锁文件中，并通过 Adapter Contract Test
验证。不得直接使用未经验证的浮动版本。

## 7.3 其他 Runtime

未来可增加 LangGraph、AutoGen 兼容实现或自研 Runtime
Adapter。只要实现平台的 Capability Contract，就不要求修改 Workflow
Engine。

------------------------------------------------------------------------

# 第八章 插件生命周期

## 8.1 生命周期

``` mermaid
stateDiagram-v2
    [*] --> UPLOADED
    UPLOADED --> VALIDATING
    VALIDATING --> REJECTED: Manifest / package invalid
    VALIDATING --> SECURITY_REVIEW: Valid
    SECURITY_REVIEW --> BLOCKED: Risk not accepted
    SECURITY_REVIEW --> INSTALLED: Approved
    INSTALLED --> ACTIVE: Health check passed
    INSTALLED --> DEGRADED: Health check failed
    ACTIVE --> DISABLED: User disables
    DISABLED --> ACTIVE: User enables
    ACTIVE --> DEPRECATED: New version replaces
```

## 8.2 安装流程

1.  上传 `.awp`；
2.  检查文件结构和 SHA-256；
3.  校验 Manifest；
4.  校验 Python 版本和依赖；
5.  检查 Capability ID 冲突；
6.  校验输入输出 JSON Schema；
7.  扫描依赖和权限；
8.  创建隔离 Worker；
9.  执行 Health Check；
10. 用户批准权限；
11. 注册 Capability；
12. 显示为 ACTIVE。

## 8.3 替换与回滚

-   同一 `plugin_id` 可安装多个版本；
-   Workflow Run 固定版本；
-   替换版本不修改历史 Run；
-   新版本通过 Contract Test 和 Regression Test 后启用；
-   发现问题可将默认版本切回旧版本；
-   不允许删除仍被历史 Run 引用的版本文件。

------------------------------------------------------------------------

# 第九章 UI Contribution

## 9.1 原则

插件不得注入任意 HTML / JavaScript。插件通过声明式 Schema
请求平台展示表单、操作和 Artifact Renderer。

## 9.2 示例

``` yaml
ui_contribution_version: "1.0"
capability_views:
  - capability_id: "research.literature.search"
    input_form:
      title: "文献检索"
      schema_ref: "schemas/search_input.json"
    output_renderers:
      - artifact_type: "literature_search_report"
        renderer: "structured_document"
    actions:
      - id: "rerun_search"
        label: "重新检索"
        permission: "capability.invoke"
```

## 9.3 平台 Renderer

V1.0 支持：

-   `form`；
-   `structured_document`；
-   `markdown`；
-   `table`；
-   `chart`；
-   `json`；
-   `code`；
-   `file_preview`；
-   `artifact_list`。

特殊 Renderer 由平台基础组审核后开发。

------------------------------------------------------------------------

# 第十章 开发工具与测试规范

## 10.1 SDK 命令建议

开发者 CLI 可以提供：

``` bash
awp plugin init my-plugin
awp plugin validate ./my-plugin
awp plugin test ./my-plugin
awp plugin package ./my-plugin
awp plugin inspect ./dist/my-plugin.awp
awp plugin install ./dist/my-plugin.awp --target local
```

CLI 仅面向插件开发者和管理员。普通用户通过 Web 界面安装、使用插件。

## 10.2 必须测试

-   Manifest Schema Test；
-   Capability Schema Test；
-   Worker Health Test；
-   Invocation Contract Test；
-   Permission Test；
-   Timeout / Cancellation Test；
-   Idempotency Test；
-   Error Handling Test；
-   Artifact Test；
-   Runtime Adapter Test；
-   Plugin Replacement Test；
-   Evaluation Benchmark。

## 10.3 错误模型

标准错误码建议：

  错误码                        含义
  ----------------------------- ------------------------
  `PLUGIN_MANIFEST_INVALID`     Manifest 无效
  `PLUGIN_VERSION_CONFLICT`     版本冲突
  `CAPABILITY_NOT_FOUND`        能力不存在
  `CAPABILITY_SCHEMA_INVALID`   输入输出 Schema 不匹配
  `PERMISSION_DENIED`           权限不足
  `WORKER_UNAVAILABLE`          Worker 不可用
  `INVOCATION_TIMEOUT`          调用超时
  `INVOCATION_CANCELLED`        调用取消
  `RESOURCE_LIMIT_EXCEEDED`     资源超限
  `ARTIFACT_ACCESS_DENIED`      Artifact 无权访问
  `DEPENDENCY_UNAVAILABLE`      依赖不可用

------------------------------------------------------------------------

# 第十一章 插件验收标准

一个插件包只有满足以下要求，才算符合 V1.0：

-   有有效 Manifest；
-   至少暴露一个 Capability；
-   每个 Capability 有输入输出 Schema；
-   能通过 SDK 独立运行；
-   能通过 Worker Protocol 调用；
-   能发布运行事件；
-   能产生 Artifact；
-   权限声明与实际行为一致；
-   不依赖平台私有数据库；
-   能完成 Contract Test；
-   能固定版本并被 Workflow 引用；
-   能在不修改 Core 代码的情况下替换实现。

多 Agent 插件还必须证明 Agent
之间有真实任务分工、结构化信息交换和结果汇总，而不是仅以不同名称包装多个
Prompt。

------------------------------------------------------------------------

# 附录 A：版本兼容策略

-   Manifest Version 与 Plugin API Version 分开；
-   Plugin Package Version 遵循 SemVer；
-   Capability Version 独立管理；
-   Workflow Run 固定所有依赖版本；
-   不兼容变更提升 MAJOR；
-   平台在安装时拒绝不兼容插件；
-   历史 Run 仍可读取旧版 Artifact 和元数据。

**文档结束**
