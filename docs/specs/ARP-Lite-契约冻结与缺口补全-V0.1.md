# ARP-Lite 契约冻结与缺口补全 V0.1

**文档类型：** Contract Freeze（接口唯一事实来源）
**版本：** V0.1
**日期：** 2026-12-09
**配套文档：**
`ARP-Lite-V0.1-插件化自动科研平台总体架构与开发规范-V1.0.md`、
`ARP-Lite-多智能体科研平台课后作业任务书-V1.1.md`

## 0. 效力与使用方式

现有两份文档偏产品与流程，接口层面存在 8 处缺口（见 §13 对照表）。本文件补齐这些缺口，
并作为**接口冲突时的唯一裁决依据**：

1. 两份文档与本文件不一致时，以本文件为准；
2. 本文件中的 Pydantic 定义是平台与插件之间的**正式契约**，学生不得修改；
3. 契约版本号为 `plugin_api_version = "0.1"`，任何破坏性变更必须升到 `0.2` 并同步所有插件；
4. 本文件随平台仓库一起发布，路径：`docs/contracts/contract-freeze-v0.1.md`。

---

## 1. 术语与身份

| 概念 | 定义 | 标识 |
|---|---|---|
| 平台核心 | Stable Core，不含科研专业逻辑 | — |
| 科研插件 | 可独立注册/运行/替换的科研能力包 | `plugin_id` |
| 阶段 | 平台编排中的一层，对应一个插件的一次执行 | `stage_id` |
| 运行 | 用户发起的一次完整科研流程 | `run_id` |
| 行动 | 一次插件执行 | `action_id` |
| 产物 | 可追溯的科研文件 | `artifact_id` |

### 1.1 ID 与命名映射（缺口 6）

历史文档同时出现 `IDEA` / `arp.idea` / `target_module` / `target_plugin_id`，统一如下：

| 阶段枚举 `stage` | 插件 ID `plugin_id` | 旧模块 ID（兼容别名） |
|---|---|---|
| `IDEA` | `arp.idea` | `IDEA` |
| `RESEARCH` | `arp.research` | `RESEARCH` |
| `WRITING` | `arp.writing` | `WRITING` |
| `REVIEW` | `arp.review` | `REVIEW` |

规则：

- 数据库、API、事件、RevisionTask 中**一律使用 `plugin_id`**；
- 平台内部状态机允许用 `stage` 枚举，二者通过本表一对一映射；
- 任何新增插件必须同时注册 `plugin_id` 与唯一 `stage`；
- 禁止出现第五个科研插件 ID 而不登记到本表。

---

## 2. 插件 Manifest（缺口：Manifest 字段与校验）

`manifest.yaml` 的字段、类型与校验规则：

| 字段 | 类型 | 必填 | 规则 |
|---|---|---|---|
| `plugin_id` | str | 是 | `^arp\.[a-z][a-z0-9_]*$`，必须已在 §1.1 登记或经平台管理员批准 |
| `display_name` | str | 是 | 1–64 字符 |
| `version` | str | 是 | PEP 440 / semver，例如 `1.0.0` |
| `plugin_api_version` | str | 是 | 本版本固定为 `"0.1"`；不兼容时必须升 `0.2` |
| `description` | str | 是 | ≤ 500 字符 |
| `entrypoint` | str | 是 | `module.path:ClassName`，必须可导入且实现 `ResearchPlugin` |
| `capabilities` | list[str] | 是 | 至少 1 项，取自 §2.1 词表 |
| `permissions` | list[str] | 是 | 取值见 §2.2，平台按此裁剪 Context |
| `input_schema` | str | 是 | Pydantic 类路径，例如 `arp_contracts.idea.IdeaRequest` |
| `output_schema` | str | 是 | 同上 |
| `ui_contributions` | object | 是 | 见 §6 |
| `timeouts` | object | 否 | `{default_seconds: 900}` |
| `model_profiles` | list[str] | 否 | 允许使用的 Model Gateway profile 名，默认 `["default"]` |

### 2.1 capabilities 词表（受控）

`literature_search`、`paper_reading`、`novelty_assessment`、`journal_fit`、`proposal_refinement`、
`research_planning`、`method_design`、`experiment_design`、`experiment_execution`、`result_analysis`、
`outline`、`drafting`、`figure_generation`、`citation_check`、`consistency_check`、
`peer_review`、`decision`、`revision_routing`。

### 2.2 permissions 词表（受控）

`model.invoke`、`literature.search`、`artifact.read`、`artifact.write`、`experiment.execute`、
`event.publish`、`project.read`。

平台在执行 `initialize()` 时按 permissions 注入 Context；未授予的能力调用直接抛
`PermissionDenied`，不得静默降级。

### 2.3 校验时机

平台启动时与每次注册时各校验一次，失败则插件状态标记为 `INVALID` 且**不参与调度**，
并产生 `plugin.invalid` 事件。

---

## 3. PluginRequest / PluginResult（缺口：统一接口数据结构）

### 3.1 PluginRequest

```python
class ArtifactRef(BaseModel):     # 完整定义见 §4
    ...

class PluginRequest(BaseModel):
    contract_version: str = "0.1"
    request_id: str
    project_id: str
    run_id: str
    stage: Literal["IDEA", "RESEARCH", "WRITING", "REVIEW"]
    plugin_id: str
    action_id: str                # 本轮行动 ID，幂等键组成部分（§9）
    task_description: str = ""
    input_artifacts: list[ArtifactRef] = []
    parameters: dict = {}
    revision_tasks: list["RevisionTask"] = []   # 返工时由平台注入
    timeout_seconds: int = 900
```

### 3.2 PluginResult

```python
class PluginStatus(str, Enum):
    COMPLETED = "COMPLETED"
    NEEDS_USER_INPUT = "NEEDS_USER_INPUT"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"

class PluginResult(BaseModel):
    contract_version: str = "0.1"
    request_id: str
    project_id: str
    run_id: str
    action_id: str
    plugin_id: str
    status: PluginStatus
    summary: str = ""
    artifacts: list[ArtifactRef] = []
    findings: list["Finding"] = []
    revision_tasks: list["RevisionTask"] = []
    metrics: dict = {}
    warnings: list[str] = []
    next_action: str | None = None
    error_code: str | None = None
    error_message: str | None = None

class Finding(BaseModel):
    finding_id: str
    category: str
    severity: Literal["info", "warning", "major", "critical"]
    description: str
    evidence_artifact_ids: list[str] = []
    confidence: float | None = None   # 0–1
```

一致性校验（平台侧强制执行）：

- `status == NEEDS_USER_INPUT`：`next_action` 必须非空；
- `status == FAILED`：`error_code` 或 `error_message` 必须非空；
- `status == COMPLETED`：`error_message` 必须为空；
- `artifacts` 中每个 `project_id` 必须等于请求的 `project_id`；
- 禁止返回裸文本作为唯一结果（结构字段必须可用）。

### 3.3 ResearchPlugin Protocol

```python
class ResearchPlugin(Protocol):
    def manifest(self) -> PluginManifest: ...
    async def initialize(self, context: PluginContext) -> None: ...
    async def validate_input(self, request: PluginRequest) -> ValidationResult: ...
    async def run(self, request: PluginRequest, context: PluginContext) -> PluginResult: ...
    async def resume(self, checkpoint: CheckpointRef, context: PluginContext) -> PluginResult: ...
    async def cancel(self, action_id: str) -> None: ...
    async def health_check(self) -> HealthStatus: ...
```

`initialize()` 幂等；`run()` 必须自己处理超时与异常并返回 `PluginResult`，
不允许把裸异常抛给平台（平台会把未捕获异常映射为 `FAILED` 并记录堆栈）。

---

## 4. ArtifactRef 与 Artifact 状态机（缺口 5）

### 4.1 正式字段（以本表为准）

| 字段 | 类型 | 说明 |
|---|---|---|
| `artifact_id` | str | `art_` + 8 位十六进制，全局唯一 |
| `project_id` | str | 所属项目 |
| `artifact_type` | str | 取自 §4.3 词表（可扩展，需登记） |
| `version` | **int** | 从 1 开始，同一 `artifact_id` 内单调递增 |
| `uri` | str | `artifact://{project_id}/{artifact_id}/v{version}`，**不是文件系统路径** |
| `relative_path` | str | 相对 Artifact Store 根目录的安全路径，禁止 `..` 与绝对路径 |
| `sha256` | str | 64 位十六进制 |
| `media_type` | str | IANA 类型 |
| `size_bytes` | int | ≥ 0 |
| `created_by_plugin` | str | `plugin_id` |
| `created_by_version` | str | 插件版本 |
| `parent_artifact_ids` | list[str] | 上游/前序版本，可空 |
| `status` | str | 见 §4.2 |
| `created_at` | str | ISO 8601 UTC |

> 说明：旧架构文档写作 `version: str`，本文件更正为 `int`；`uri` 只作逻辑标识，
> 平台不向插件暴露真实文件路径。

### 4.2 Artifact 状态机

```
DRAFT -> SUBMITTED -> UNDER_REVIEW -> APPROVED
                           |              |
                           v              v
                       REJECTED      SUPERSEDED
任意状态 -> ARCHIVED（仅用户/平台归档）
```

- 已 `APPROVED` 的 Artifact **不允许原地覆盖**，修改必须生成新版本并写 `parent_artifact_ids`；
- 插件默认只能创建 `DRAFT`；需要人工确认的产物由平台在审批通过后置为 `APPROVED`。

### 4.3 artifact_type 词表（V0.1）

`idea_audit_report`、`research_proposal`、`related_work_report`、`method_specification`、
`algorithm_pseudocode`、`experiment_protocol`、`source_code`、`experiment_run`、
`experiment_results`、`raw_data`、`figure`、`manuscript`、`claim_evidence_map`、
`review_report`、`review_decision`、`revision_task`、`revision_report`、`references`。

---

## 5. RevisionTask（缺口：字段与路由）

```python
class RevisionTask(BaseModel):
    revision_id: str
    project_id: str
    source_run_id: str
    source_review_id: str | None = None
    target_plugin_id: str            # 只能是 §1.1 中的四个 plugin_id
    issue_category: str              # 取自路由表
    severity: Literal["minor", "major", "critical"]
    description: str
    evidence_refs: list[str] = []    # artifact_id 列表
    required_actions: list[str]      # 至少 1 条
    acceptance_criteria: list[str]   # 至少 1 条
    max_attempts: int = 2
    status: Literal["OPEN", "ASSIGNED", "RUNNING", "RESOLVED", "DISMISSED"] = "OPEN"
```

路由规则（平台强制）：

- `issue_category → target_plugin_id` 的映射表由平台维护（`configs/revision_rules.yaml`），
  REVIEW 插件只能「建议」，最终以规则表校验结果为准；
- 映射不命中且无默认目标 → 任务进入 `HUMAN_REVIEW_REQUIRED`，不得自动路由；
- 每轮返工完成后，`status` 从 `RUNNING` 置为 `RESOLVED` 需要有验收证据
  （目标插件的新 Artifact 版本或 Re-review 通过）。

---

## 6. UI Contribution JSON Schema（缺口 2）

### 6.1 结构

```yaml
ui_contributions:
  workspace:
    input_forms:                     # 可选
      - id: experiment_configuration
        schema: ExperimentConfig     # Pydantic 类路径，平台渲染通用表单
    actions:                         # 可选
      - id: approve_experiment_plan
        label: 确认实验方案
        requires_approval: true      # 是否需要人工二次确认
  editor:
    artifact_types:                  # 必填至少 1 项（该插件产出的类型）
      - experiment_protocol
    renderers:                       # 可选，未声明则用默认 renderer
      - artifact_type: experiment_protocol
        renderer: structured_document
    actions:                         # 可选
      - id: rerun_experiment
        label: 重新运行
```

### 6.2 renderer 受控枚举

`markdown`、`structured_document`、`table`、`chart_and_table`、`code`、`json`、`image`。

禁止插件自带 JS/HTML；特殊视图需平台新增 renderer 并在本文件登记。

### 6.3 校验规则（UI Contribution Test 的判定依据）

1. `plugin_id` 声明的 `artifact_types` 必须 ⊆ 该插件实际可能产出的类型（§4.3）；
2. 每个 `renderer` 必须在受控枚举内且与 `artifact_type` 兼容（如 `figure → image`）；
3. 每个 `action.id` 必须在 `GET /api/v1/plugins/{plugin_id}/actions` 中有对应实现，
   且声明了 `method`、`path`、`input_schema`；
4. 同一界面内 `action.id` 全局唯一；
5. 校验失败 → 插件 `INVALID`，不得进入演示。

---

## 7. Experiment Runner 协议（缺口 1、7）

### 7.1 边界

- RESEARCH 插件**不直接执行**代码，只能提交 `ExperimentSpec` 给 Runner；
- Runner 是独立服务（独立进程/容器），持有 Docker 权限；API 进程不得持有 Docker Socket；
- Runner 与平台之间只通过 HTTP + JSON 交换（V0.1 不用消息队列）。

### 7.2 ExperimentSpec

```python
class ExperimentSpec(BaseModel):
    experiment_id: str = ""            # 为空时由 Runner 生成
    project_id: str
    run_id: str
    action_id: str
    plugin_id: str = "arp.research"
    benchmark_id: str                  # 例如 "q_learning_maximization_bias"
    entrypoint: list[str]              # 只允许白名单脚本，例如 ["python","run_benchmark.py"]
    params: dict = {}
    seeds: list[int] = [0, 1, 2]
    timeout_seconds: int = 600
    cpu_limit: float = 1.0
    memory_limit_mb: int = 2048
    network: bool = False              # V0.1 默认禁网
    input_artifact_ids: list[str] = []
```

### 7.3 Runner HTTP API

| Method | Path | 说明 |
|---|---|---|
| POST | `/v1/experiments` | 提交实验，返回 `experiment_id` 与初始状态 |
| GET | `/v1/experiments/{id}` | 查询状态：`QUEUED/RUNNING/SUCCEEDED/FAILED/TIMEOUT` |
| GET | `/v1/experiments/{id}/logs` | 日志（stdout/stderr 合并，按行） |
| POST | `/v1/experiments/{id}/cancel` | 取消 |
| GET | `/v1/healthz` | 健康检查 |

提交响应：

```json
{"experiment_id": "exp_1a2b3c4d", "status": "QUEUED", "idempotent_replay": false}
```

完成结果：

```json
{
  "experiment_id": "exp_1a2b3c4d",
  "status": "SUCCEEDED",
  "exit_code": 0,
  "duration_ms": 8123,
  "metrics": {"q_rmse_mean": 0.19, "overestimation_bias_mean": 0.04},
  "artifacts": [
    {"artifact_type": "raw_data", "filename": "raw_runs.csv", "sha256": "...", "size_bytes": 18234},
    {"artifact_type": "experiment_results", "filename": "metrics_by_seed.csv", "sha256": "...", "size_bytes": 902}
  ],
  "error_message": null
}
```

### 7.4 幂等（缺口 7）

- 提交时幂等键：`experiment:{project_id}:{run_id}:{action_id}:{benchmark_id}:{sha256(spec)}`；
- 相同幂等键再次提交 → 返回已有 `experiment_id` 且 `idempotent_replay: true`，不得重复执行；
- Runner 侧以幂等键建唯一索引；
- 平台侧对「插件 run」也使用幂等键：`run:{project_id}:{run_id}:{stage}:{plugin_id}:{plugin_version}`，
  重复请求返回已有结果。

### 7.5 隔离要求（V0.1 必须满足）

非 root、默认禁网、CPU/内存/超时限制、输入只读挂载、输出独立目录、
不挂载宿主机 Docker Socket、不注入模型 API Key、只执行白名单 entrypoint。

---

## 8. Checkpoint 语义（缺口 4）

### 8.1 触发点（平台创建）

| 时机 | checkpoint_type |
|---|---|
| 阶段开始前 | `STAGE_START` |
| 插件返回 `NEEDS_USER_INPUT` 前 | `AWAITING_APPROVAL` |
| 实验执行前后 | `EXPERIMENT_PRE` / `EXPERIMENT_POST` |
| 论文初稿完成后 | `DRAFT_READY` |
| Revision 分派前 | `REVISION_BEFORE` |
| Re-review 完成后 | `RE_REVIEW_DONE` |

### 8.2 内容

```python
class CheckpointRef(BaseModel):
    checkpoint_id: str
    project_id: str
    run_id: str
    stage: str
    plugin_id: str
    plugin_version: str
    checkpoint_type: str
    created_at: str
```

平台同时保存：当前状态、已完成子任务列表、输入 Artifact 引用、输出 Artifact 引用、
插件版本、必要配置、模型配置指纹。**不保存模型隐藏推理过程与对话原文。**

### 8.3 恢复规则

1. 恢复只允许在「同一 `plugin_api_version` + 同一插件版本」下进行；
2. 已确认成功的外部副作用（实验、文件写入）不得重复执行，先查幂等记录；
3. 恢复后从 `checkpoint_type` 对应的下一步继续，不重跑已完成阶段；
4. MAF 内部 checkpoint 只作为插件内部优化手段，**不能替代**平台 checkpoint；
5. 版本不匹配时禁止自动恢复，进入 `HUMAN_REVIEW_REQUIRED`。

---

## 9. 版本兼容与插件替换判定（缺口 3）

- `plugin_api_version` 采用 `MAJOR.MINOR`：
  - `MINOR` 升级：只新增可选字段/枚举值，旧插件可继续运行；
  - `MAJOR` 升级：破坏性变更，必须同时升级平台与所有插件。
- Manifest 校验：`plugin_api_version` 必须与平台支持的版本**完全一致**（V0.1 只支持 `"0.1"`）。
- Plugin Replacement Test 判定（全部满足才算通过）：
  1. 新版本 Manifest 通过校验；
  2. 用同一份固定输入跑旧版与新版，均产出合法 `PluginResult`；
  3. 新项目使用新版本、历史 Run 仍绑定原版本（数据库可查）；
  4. 不修改平台核心代码（`git diff` 不涉及 `core/`）；
  5. 至少一项质量或成本指标有记录对比。

---

## 10. 检索边界与引用核验（缺口 8，最高风险项）

### 10.1 V0.1 检索范围

- **只允许在教师提供的语料内检索**：`corpus/` 目录（PDF/摘要 + `references.bib`，20–40 篇）；
- 平台提供唯一检索工具 `literature.search`，接口：

```python
class LiteratureSearchRequest(BaseModel):
    query: str
    top_k: int = 5
    year_from: int | None = None

class LiteratureHit(BaseModel):
    doc_id: str                 # 语料内 ID，如 "hasselt2010"
    title: str
    year: int
    abstract: str
    path: str                   # corpus 内相对路径
    score: float
```

- 禁止插件联网抓取；如需扩展语料，由教师更新 `corpus/` 并在本文登记版本。

### 10.2 引用核验规则（WRITING/REVIEW 评分依据）

1. 正文引用必须能在 `references.bib` 或语料中找到对应条目，否则判为**虚构引用**（一票否决）；
2. 每条引用需记录 `doc_id → 正文位置` 映射（Evidence Map 的一部分）；
3. 无法核验的引用必须标注 `unverified`，且不得出现在结论性论断中。

### 10.3 与任务书评分的对应

任务书 §5.6「文献检索与核验 12 分」只评「语料内检索质量」，
不评「全网检索覆盖率」；超出语料的外部引用不计分、编造引用判一票否决。

---

## 11. 事件 Schema（缺口：SSE 契约）

### 11.1 事件类型

`run.started`、`run.paused`、`run.resumed`、`run.completed`、`run.failed`、
`stage.started`、`stage.completed`、`stage.failed`、`agent.started`、`agent.status`、
`tool.started`、`tool.completed`、`artifact.created`、`approval.required`、`approval.resolved`、
`review.decision`、`revision.created`、`revision.resolved`、`plugin.invalid`、`checkpoint.saved`。

### 11.2 必填字段

```json
{
  "event_id": "evt_...",
  "timestamp": "2026-12-09T08:00:00Z",
  "project_id": "proj_...",
  "run_id": "run_...",
  "stage": "IDEA",
  "plugin_id": "arp.idea",
  "agent_id": null,
  "event_type": "stage.started",
  "payload": {}
}
```

### 11.3 SSE 格式

`GET /api/v1/runs/{run_id}/events` 返回 `text/event-stream`：

```
event: stage.started
data: {"event_id":"evt_...","stage":"IDEA",...}

```

- 客户端断线重连使用 `Last-Event-ID`（值即 `event_id`）；
- 服务端从数据库按 `event_id` 之后的记录续推；
- 心跳每 15 秒发送注释行 `: ping`。

---

## 12. Run / Stage 状态机（唯一枚举）

```python
class RunStatus(str, Enum):
    CREATED = "CREATED"
    IDEA_RUNNING = "IDEA_RUNNING"
    WAITING_IDEA_APPROVAL = "WAITING_IDEA_APPROVAL"
    RESEARCH_RUNNING = "RESEARCH_RUNNING"
    WAITING_EXPERIMENT_APPROVAL = "WAITING_EXPERIMENT_APPROVAL"
    EXPERIMENT_RUNNING = "EXPERIMENT_RUNNING"
    WAITING_RESEARCH_APPROVAL = "WAITING_RESEARCH_APPROVAL"
    WRITING_RUNNING = "WRITING_RUNNING"
    REVIEW_RUNNING = "REVIEW_RUNNING"
    REVISION_REQUIRED = "REVISION_REQUIRED"
    REVISION_RUNNING = "REVISION_RUNNING"
    FINAL_APPROVAL = "FINAL_APPROVAL"
    COMPLETED = "COMPLETED"
    PAUSED = "PAUSED"
    CANCELLED = "CANCELLED"
    FAILED_RETRYABLE = "FAILED_RETRYABLE"
    FAILED_TERMINAL = "FAILED_TERMINAL"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
```

迁移表（关键边）：

| From | 允许的 To |
|---|---|
| CREATED | IDEA_RUNNING, CANCELLED |
| IDEA_RUNNING | WAITING_IDEA_APPROVAL, FAILED_RETRYABLE, FAILED_TERMINAL |
| WAITING_IDEA_APPROVAL | IDEA_RUNNING（要求修改）、RESEARCH_RUNNING（批准）、CANCELLED |
| RESEARCH_RUNNING | WAITING_EXPERIMENT_APPROVAL, WAITING_RESEARCH_APPROVAL, FAILED_* |
| WAITING_EXPERIMENT_APPROVAL | RESEARCH_RUNNING（改方案）、EXPERIMENT_RUNNING（批准）、CANCELLED |
| EXPERIMENT_RUNNING | WAITING_RESEARCH_APPROVAL, FAILED_RETRYABLE, FAILED_TERMINAL |
| WAITING_RESEARCH_APPROVAL | RESEARCH_RUNNING（补实验）、WRITING_RUNNING（批准） |
| WRITING_RUNNING | REVIEW_RUNNING, FAILED_* |
| REVIEW_RUNNING | REVISION_REQUIRED, FINAL_APPROVAL, HUMAN_REVIEW_REQUIRED |
| REVISION_REQUIRED | REVISION_RUNNING, HUMAN_REVIEW_REQUIRED |
| REVISION_RUNNING | REVIEW_RUNNING（re-review）、FAILED_* |
| FINAL_APPROVAL | COMPLETED, REVISION_REQUIRED |
| 任意运行态 | PAUSED、CANCELLED |

`Stage` 状态：`PENDING → RUNNING → COMPLETED | NEEDS_USER_INPUT | FAILED | CANCELLED`。

---

## 13. 缺口对照表

| # | 缺口 | 本文对应章节 | 已回填到 |
|---|---|---|---|
| 1 | Experiment Runner 协议（Spec/API/结果/隔离） | §7 | 架构 §10.3 |
| 2 | UI Contribution JSON Schema 与校验规则 | §6 | 架构 §4.8、任务书 §4.7 |
| 3 | 插件版本兼容与替换判定 | §9 | 架构 §6.2、任务书 §9.4 |
| 4 | Checkpoint 语义与恢复规则 | §8 | 架构 §8.4 |
| 5 | ArtifactRef 字段冲突（version/uri/hash） | §4 | 架构 §7.2 |
| 6 | 模块名与插件名映射 | §1.1 | 架构 §4.1、任务书 §2.1 |
| 7 | 幂等键定义 | §7.4 | 架构 §8.3、任务书 §10.3 |
| 8 | 文献检索边界与引用核验 | §10 | 任务书 §5.2、§14.2 |
| 附 | 事件与 SSE 契约 | §11 | 架构 §8.5 |
| 附 | Run/Stage 状态机唯一枚举 | §12 | 架构 §8.2 |
| 附 | PluginRequest/PluginResult 正式结构 | §3 | 架构 §4.5 |

---

**文档结束。** 本文件与平台代码 `shared/contracts/` 下的 Pydantic 定义一一对应，
修改任一侧都必须同步另一侧并升版本号。
