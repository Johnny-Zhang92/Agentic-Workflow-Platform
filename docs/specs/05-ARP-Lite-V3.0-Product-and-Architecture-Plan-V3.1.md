# ARP-Lite V3.0 产品定位与总体技术架构规划（V3.1 修订版）

> **文档类型：** 产品定位与总体技术架构规划
> **版本：** V3.1（基于 V3.0 评审修订）
> **日期：** 2026-12-10
> **状态：** Phase 0 执行中（前两项硬门槛 PoC 已通过，见附录 A）
> **主要执行底座：** Microsoft Agent Framework（MAF，锁定 `agent-framework-core==1.27.0`）

## 0. 本版相对 V3.0 的修订

| # | V3.0 的写法 | V3.1 的修订 | 理由 |
|---|---|---|---|
| 1 | 硬约束 1–4：图定义、调度、路由、Checkpoint 全部"必须基于 MAF" | 改为**执行经 MAF，描述归平台**：平台持有可序列化的 Workflow Spec，Adapter 编译成 MAF `Workflow` | 插件注册、模板、版本 diff、可视化都需要可序列化描述，那是产品数据；MAF 1.x 仍在演进（今天已遇到 API 细节变更） |
| 2 | "子工作流组合"仅一句"以选定版本验证为准" | 升为 Phase 0 第一个硬门槛，附判据与降级方案；**已通过** | 它是整个两层架构的承重墙 |
| 3 | 人工审批只在 §6.5 生命周期里一笔带过 | 单列"门禁协议"，明确等待、恢复、超时的落点；**已通过跨进程恢复 PoC** | 四道门禁是科研流程的主干，不是附属功能 |
| 4 | 依赖 `agent-framework`、`pinned-version` 占位 | 只装 `agent-framework-core`（+按需 provider）；给出体积/包数/import 基线 | 实测 umbrella 包使 API 镜像 2.05 GB / 219 包；core-only 后 452 MB / 33 包 |
| 5 | 验收只有"有没有" | 增加时延、成本、质量三类指标与预算上限 | 4 插件 × 4–5 Agent 的真实运行开销会决定演示是否可用 |
| 6 | 未提迁移 | 增加 Strangler 迁移路径：IDEA 插件先行，旧 orchestrator 并行保留至 Phase 3 | 现有 V0.2 可演示，不能在升级期失去可演示状态 |
| 7 | 未区分框架事件与产品事件 | 明确 **Product Event Bus 是唯一真源**，MAF 事件只作 trace 层 | 否则前端会被框架事件演进绑架 |

## 1. 执行摘要

ARP-Lite 是一个**建立在成熟 Agent Harness 之上的可视化多智能体科研工作平台**：科研是首个垂直场景，Agent Workflow 的设计、组合、运行与观察是平台本身的能力。

平台不重写 Agent 运行时，也不重写图执行引擎；它建设的是科研产品层：项目与科研上下文、插件注册与版本、工作流规格与运行管理、产物与证据链、执行可视化、人工审批、质量与成本评价。

四个基础插件（IDEA / RESEARCH / WRITING / REVIEW）既是首批垂直应用，也是学生学习多智能体系统的工程载体。

## 2. 产品定位与用户

| 用户 | 主要需求 |
|---|---|
| 科研人员 | 组合科研 Agent 工作流，管理研究过程与成果 |
| 学生 | 学习 Agent 角色设计、协作拓扑与 Workflow 工程 |
| 插件开发者 | 独立开发、测试、注册、替换插件 |
| 教师 / 管理者 | 分配任务、观察运行、评价结果 |

价值主张：不是"又一个聊天机器人"，而是**能设计、运行、调试、评价多智能体系统的工作环境**。

## 3. 架构决策

### 3.1 一条原则：执行经 MAF，描述归平台

| 层 | 归属 | 内容 |
|---|---|---|
| 执行 | MAF | Agent 运行、图调度、边路由、消息分发、Checkpoint、事件发射 |
| 描述 | ARP-Lite | Workflow Spec（可序列化）、插件 Manifest、输入输出 Schema、运行记录、审批决策 |
| 产品 | ARP-Lite | Workspace / Editor、项目与上下文、产物与证据、可视化、质量评价 |

平台不允许出现第二个图执行引擎；但平台**必须**拥有自己的 Workflow Spec——否则插件注册表、版本 diff、拓扑渲染和模板管理都无处安放。

### 3.2 两层 Workflow 与三种边界协议

```text
Parent Workflow（平台组装）
  ├── [边界协议 1] 插件输入：结构化 payload + ArtifactRef
  ├── WorkflowExecutor(plugin.idea)        ← 插件内部是完整 MAF Workflow
  ├── [边界协议 2] 插件输出：yield_output → 父图消息
  ├── WorkflowExecutor(plugin.research)    ← 内部含人工门禁
  ├── [边界协议 3] 门禁：request_info → 父图 → 外部审批 → responses
  └── WorkflowExecutor(plugin.writing) → plugin.review
```

三个协议对应三种消息约定（附录 A 已实测）：

1. **插件输出**：插件内的终态 executor 用 `ctx.yield_output(...)` 声明产物；父图 `WorkflowExecutor(..., allow_direct_output=False)` 会把它作为**消息**交给下一节点。设为 `True` 则直接成为父图终态输出并中止后续边——这是"插件串联"与"插件作为终点"的区别，SDK 必须显式声明。
2. **插件输入**：父图消息进入子图起点 executor，类型需与子图 `start_executor` 的 handler 注解兼容。
3. **门禁**：子图内 `ctx.request_info(..., response_type=..., request_id=...)`，父图侧必须 `propagate_request=True`，否则请求被静默吞掉、运行停在 `IDLE`（**已实测**）。

### 3.3 硬约束（V3.1）

1. 所有 Agent 执行与图执行必须经过 MAF Runtime Adapter，不得旁路。
2. 平台不实现节点调度、边路由、消息分发、Checkpoint 引擎。
3. 平台**必须**持有可序列化的 Workflow Spec；Spec 是注册、版本、模板、可视化的真源。
4. 插件内部工作流与平台级工作流使用同一 MAF Runtime 与同一份版本锁定。
5. 事件：平台自有 Product Event Bus 为唯一真源；MAF 事件经映射写入 trace 层，用 `run_id + node_id` 关联。
6. 未验证的 MAF 能力不得写入产品承诺；先进 Phase 0 PoC，再决定"原生"还是"适配层"。
7. 依赖只能来自锁定清单；新增依赖需附体积与 import 影响。

### 3.4 MAF 1.27.0 能力矩阵（实测）

| 能力 | API | 状态 | 证据 |
|---|---|---|---|
| Agent 执行 | `Agent(client=..., instructions=...)` / `agent.run()` | ✅ | MAF 工作流端到端已上线 |
| 自定义 ChatClient | `BaseChatClient._inner_get_response` | ✅（有坑） | `instructions` 走 `options["instructions"]`，不是 system message；自定义 client 默认不支持 tool calling |
| 图构建 | `WorkflowBuilder` + `add_chain/add_edge/add_fan_out_edges/add_fan_in_edges/add_switch_case_edge_group` | ✅ | PoC-01 |
| 并行 fan-out / fan-in | 边组 | ✅ | 300/250/200 ms 三路，墙钟 302 ms（串行 750 ms） |
| 子图组合 | `WorkflowExecutor(workflow, id=..., allow_direct_output=..., propagate_request=...)` | ✅ | PoC-01 |
| 人工门禁 | `ctx.request_info` + `@response_handler` | ✅（跨进程） | PoC-01：进程重启后从 checkpoint 恢复 |
| Checkpoint | `FileCheckpointStorage` / `InMemoryCheckpointStorage` + `run(checkpoint_id=...)` | ✅ 单机 | PoC-01：JSON 文件落盘，新进程恢复成功 |
| 事件 | `WorkflowEvent` / `WorkflowRunResult.get_outputs()/get_request_info_events()/status_timeline()` | ✅（父图只看边界） | PoC-03：父图事件流只含 `WorkflowExecutor` 节点，子图内部 executor 事件不外泄 |
| 拓扑导出 | `Workflow.to_dict()`（executors/edge_groups/start）+ `WorkflowViz.to_mermaid()` | ✅ | PoC-05：mermaid 含 fan-in 汇合节点，可直接喂 React Flow |
| 编排模式 | `SequentialBuilder` / `ConcurrentBuilder` / `GroupChatBuilder` / `HandoffBuilder` / `MagenticBuilder` | 未单独验证（图纸能力） | 与 `add_chain`/`add_fan_out_edges` 同源，Phase 1 用 Spec 编译时不依赖 Builder |
| 声明式工作流 | `agent_framework_declarative.WorkflowFactory.create_workflow_from_yaml` | ⚠️ 受限 | PoC-05：字面量 YAML 可执行；任何 `=` 表达式（含 If 条件、变量引用）需 PowerFx + dotnet，本机不可用 |

### 3.5 降级方案（预先约定）

| 失效点 | 降级 |
|---|---|
| 子图组合在复杂场景不稳定 | 插件用 `Workflow.as_agent()` 包装成 Agent，再进入父图；仍不成则平台层编排多个独立 run，事件按 run_id 合并（牺牲单图可视化，保住产品能力） |
| Checkpoint 无法跨进程恢复 | 门禁退回平台层：run 停在 `WAITING_*`，批准后新建一次续跑，checkpoint 仅作审计 |
| MAF 事件不足以驱动 UI | 平台事件由 Adapter 在 executor 边界主动发射，不完全依赖框架事件 |

## 4. 系统架构

```text
UI            Research Workspace │ Research Editor │ Plugin & Workflow Management
─────────────────────────────────────────────────────────────────────────────
应用层        Project Manager │ Plugin Registry │ Workflow Spec Registry
              Run Manager │ Research Context │ Artifact Manager
              Approval Manager │ Trace / Evaluation │ MAF Runtime Adapter
─────────────────────────────────────────────────────────────────────────────
执行层        MAF Workflow（Parent + Plugin Sub-workflows）/ Executors / Agents
─────────────────────────────────────────────────────────────────────────────
数据          PostgreSQL（元数据）│ 本地文件（产物）│ Git（代码与 Spec 版本）
外部          Model Gateway │ Tools / MCP │ Experiment Sandbox（容器）
```

| 模块 | 负责 | 不负责 |
|---|---|---|
| Project Manager | 项目、成员、阶段、权限 | Agent 执行 |
| Plugin Registry | 发现、注册、版本、依赖、启停 | 插件内部执行 |
| Workflow Spec Registry | Spec 存储、模板、版本、diff | 图调度 |
| Run Manager | 运行实例、启动/暂停/恢复/取消、状态机 | 节点执行 |
| Research Context | 项目级长期上下文与按需注入 | 替代 MAF 会话上下文 |
| Artifact Manager | 文件、版本、血缘、引用 | 把大文件塞进消息 |
| Approval Manager | 门禁记录、决策、超时 | 重写执行引擎 |
| Trace / Evaluation | 事件汇聚、执行视图、质量与成本 | 模拟轨迹 |

**运行真源**：`runs` 表记录 ARP 侧运行状态；`workflow_events` 表记录产品事件；MAF 的 checkpoint 文件与事件作为 trace 附属。

## 5. 插件体系

### 5.1 插件 = 一个可独立运行的能力包

```text
plugins/arp.idea/
├── manifest.yaml          # 元数据、IO schema、能力、权限、UI 贡献
├── plugin.py              # factory: build_runtime(config, services) -> PluginRuntime
├── agents/                # 角色 Agent 定义
├── skills/                # 专业知识包（见 5.3）
├── tools/                 # 工具实现（检索、校验、实验提交）
├── workflows/             # MAF Workflow 定义
├── schemas/               # 输入输出 Pydantic 模型
├── validators/            # 输出结构/质量检查
└── tests/                 # agent / workflow / 异常 / 输出测试
```

### 5.2 工厂返回 PluginRuntime

```python
def build_runtime(config, services) -> PluginRuntime:
    """services 注入 model gateway / artifact store / event bus / corpus 检索。"""
```

`PluginRuntime` 至少包含：`workflow`（MAF Workflow）、`input_schema`、`output_schema`、`self_test()`。仅返回 Workflow 无法支撑"插件可独立运行、可自测"这条验收。

### 5.3 Skill 的定义

MAF 没有名为 Skill 的一等概念。ARP 约定：**Skill = 可被注入的领域知识与操作规范包**（`SKILL.md` + 可选脚本/示例），由 PluginRuntime 在构建 Agent 时注入 `instructions` 或作为工具暴露。SDK 必须写明这一点，避免学生寻找不存在的 API。

### 5.4 Manifest（修订要点）

| 字段 | 修订 |
|---|---|
| `plugin.id` | 统一为 `arp.idea` / `arp.research` / `arp.writing` / `arp.review`（与现有注册表、Revision 路由一致） |
| `runtime.framework` | `microsoft-agent-framework`，`api: "agent-framework-core==1.27.0"`（可判定的版本表达式，不用占位符） |
| `entrypoint` | `module: plugin`、`factory: build_runtime` |
| `workflow.topology` | 允许的值：`sequential` / `concurrent` / `group_chat` / `handoff` / `magentic` / `custom`；选 `custom` 需在 PR 说明理由 |
| `capabilities` | `agents/skills/tools/workflow` 之外增加 `human_gate: bool` |

### 5.5 插件输入输出约束（沿用 V3.0）

版本化 Schema；跨插件只传结构化数据与 ArtifactRef；不传全量论文与日志；重要决策记录来源；失败带可识别错误类别；不假设其他插件内部 Agent 名称或私有状态。

## 6. 科研上下文与产物

- **Research Context**：项目目标、Idea、研究问题与假设、已确认决策、文献、方法与实验、当前论文版本、审稿意见。按阶段选择性注入，不整包塞进消息。
- **Artifact 类型**：Idea / Literature / Method / Experiment / Writing / Review / Trace。沿用现有 Artifact Store（版本链 + SHA256 + 血缘）。
- **证据追溯**：Claim → Experiment Result → (Config / Code Revision / Seeds / Raw Metrics)；Claim → Literature Evidence → (Metadata / DOI / Passage)。第一版只做引用与基本关联，不做知识图谱。

## 7. 前端

- **Workspace 三栏**：左（项目、插件、阶段）/ 中（拓扑 + 执行状态 + 产物）/ 右（Agent 详情、事件、审批）。
- **Editor**：Markdown 优先；章节导航；版本与 diff；引用/证据关联；审稿意见与修改任务。
- **拓扑数据来源**：Workflow Spec（平台真源），状态来自产品事件；`WorkflowViz` 用于校核，不作为唯一来源。

## 8. 依赖与工程约束

| 项 | 约束 | 现状 |
|---|---|---|
| 依赖清单 | 仅 `agent-framework-core` + 明确 provider | `agent-framework-core==1.27.0`（7 个传递依赖） |
| 禁止 | umbrella `agent-framework`（拉入 31 个 `agent-framework-*`、azure/openai/anthropic/mem0/qdrant 等） | 已移除 |
| 镜像体积 | API 镜像 ≤ 600 MB | 452 MB（改前 2.05 GB） |
| 包数量 | ≤ 50 | 33（改前 219） |
| import 成本 | `import agent_framework` ≤ 100 ms，且不得触发 .NET/pythonnet | 28 ms；declarative 例外（163 ms + clr patch），若使用需独立进程 |
| CI 断言 | 体积、包数、import 时间进 CI | 待接入 |

## 9. 安全与权限

- 默认只加载受信任插件；插件 Manifest 声明权限；
- 模型密钥不进插件进程，经 Model Gateway 注入；
- 插件代码在独立容器/子进程执行，项目数据只读挂载，网络白名单；
- 实验代码在 Docker Sandbox 执行（复用现有 Runner）；
- 重要产物写入前保留版本；审批记录用户、时间、决策；
- 失败保留可诊断事件。

## 10. 质量与成本验收

每个插件、每次运行必须可度量：

| 指标 | 采集 | 预算（MVP） |
|---|---|---|
| P95 时延 | run 记录 | 单插件 ≤ 180 s |
| 模型调用次数 / token | Model Gateway 计数 | 单插件 ≤ 20 次调用 |
| 质量分 | rubric + LLM-as-judge + 人工抽检 | 与人工一致性 ≥ 0.7（Cohen's κ 或一致率） |
| 失败可诊断率 | 事件完整度 | 100% 运行有结构化错误 |

预算不是目标，是**上限**：超过则先优化拓扑或减少并行轮次，而不是加机器。

## 11. 迁移路径（Strangler）

| 阶段 | 动作 | 保留 |
|---|---|---|
| M1 | 引入 MAF Runtime Adapter + Workflow Spec；IDEA 插件双实现（旧 plugin.py / 新 MAF workflow），feature flag 切换 | 旧 orchestrator 全量保留 |
| M2 | RESEARCH 接入 MAF；门禁改由 MAF request_info 驱动（或平台层续跑） | 旧 Revision 路由继续可用 |
| M3 | 四插件全部 MAF 化；Parent Workflow 接管主流程 | 旧状态机降级为兼容层 |
| M4 | 删除旧 orchestrator 状态机与重复事件路径 | — |

任何阶段都必须保证"仓库默认分支可演示"。

## 12. 实施路线

### Phase 0：能力验证与基线冻结（进行中）

| # | PoC | 判据 | 状态 |
|---|---|---|---|
| 1 | 子图组合（插件图嵌入父图） | 事件、输出转发、错误传播、并行度可观测 | ✅ 已通过 |
| 2 | 门禁等待与跨进程恢复 | 进程被杀后从 checkpoint 恢复并完成 | ✅ 已通过 |
| 3 | 框架事件 → 产品事件映射 | 仅凭产品事件即可渲染拓扑与状态 | ⚠️ 部分通过（内部节点不可见，见 A.4） |
| 4 | 依赖最小化与版本锁定 | 镜像 ≤ 600 MB、包 ≤ 50、import ≤ 100 ms | ✅ 已达成 |
| 5 | 声明式 YAML ↔ 可视化 ↔ 版本 diff | 同一 Workflow 可被 YAML 定义、渲染、diff | ⚠️ 部分通过（表达式受限，见 A.5） |

交付：MAF 能力矩阵（本文 §3.4）、两层 Workflow PoC（`scripts/poc/`）、Manifest 与 IO 协议初稿、技术风险清单。

**未通过前不进入大规模平台开发**；已通过两项，可开始 Phase 1 的骨架工作（不含插件业务逻辑）。

### Phase 1：平台 MVP

Workspace / Editor 骨架、Plugin Registry、Workflow Spec Registry、Run Manager、MAF Adapter、事件展示、Artifact Manager、项目与运行持久化。

验收：一个插件可注册、启动、展示内部 Agent 过程、产出可查看产物。

### Phase 2：四插件并行开发

四个插件按统一 Manifest / PluginRuntime / 预算指标交付，可独立运行与测试。

### Phase 3：Parent Workflow 集成

动态加载、子图组合、跨插件产物传递、人工门禁、返工路由、产物追溯。

### Phase 4：Workflow Studio

Spec 模板、声明式配置、可视化编辑（输出 MAF declarative/Workflow Spec）、导入导出、插件版本兼容、质量评价。

## 13. 验收标准

### 13.1 平台

- [ ] Workspace / Editor 可用；
- [ ] 插件发现、注册、配置、运行；
- [ ] 执行经 MAF（无第二套引擎）；
- [ ] 父图与插件图均可视化；
- [ ] 事件可追溯；
- [ ] 人工审批可暂停/恢复；
- [ ] 产物版本与证据链可查。

### 13.2 插件

- [ ] 四插件可独立运行、测试、替换；
- [ ] 每插件 ≥3 Agent，且有明确的角色分工与信息传递（不以数量计分）；
- [ ] 使用 MAF Workflow（或声明式 Spec）定义；
- [ ] 结构化输入输出 + Schema 校验；
- [ ] 至少一次真实工具调用；
- [ ] 满足 §10 的时延/成本/质量预算。

### 13.3 工作流

- [ ] 四插件可组合为父图并由 MAF 执行；
- [ ] 并行、汇总、路由、讨论等协作可观测；
- [ ] 门禁跨进程可恢复（已通过 PoC，产品侧待接）；
- [ ] Checkpoint 能力按实测范围实现，不虚构。

### 13.4 教学

学生能解释：角色设计、任务分解、拓扑选择、Workflow 定义、Agent 通信与共享状态、工具与 Skill 使用、测试与评价方法。

## 14. 明确不做

自研 Harness / Workflow Engine / 调度与路由 / Checkpoint 引擎；自研大模型；分布式 Agent 集群；公共插件市场；无约束执行第三方代码；第一版拖拽编辑器；完全无人参与的自主科研。

## 附录 A：Phase 0 PoC-01 记录（2026-12-10）

脚本：`scripts/poc/maf_two_layer_poc.py`（`pause` / `resume` 两个进程模式）。

### A.1 结论

| 问题 | 结论 |
|---|---|
| 插件图能否作为父图节点？ | 能。`WorkflowExecutor(sub_workflow, id=..., allow_direct_output=False)` |
| 并行度是否真实？ | 是。三路 300/250/200 ms，墙钟 302 ms（串行 750 ms） |
| 子图产物如何交给下一个插件？ | 子图终态 `yield_output` → 父图作为消息转发；`allow_direct_output=True` 会直接成为父图终态并中止后续边 |
| 子图内的门禁能否到达父图？ | 仅当 `propagate_request=True`；默认 `False` 会静默吞掉请求，运行停在 `IDLE` |
| 进程重启后能否恢复？ | 能。新进程重建同构 workflow + 同一 `FileCheckpointStorage`，`run(checkpoint_id=..., responses={request_id: True})` 完成剩余节点 |

### A.2 踩坑清单（Plugin SDK 需固化）

1. handler 的消息注解必须是**裸类型**（`dict`），写 `dict[str, Any]` 会触发 `TYPE_COMPATIBILITY` 校验失败。
2. fan-in 边组把上游消息聚成 `list[T]` 一次性送入目标，目标需按 `list[T]` 注解。
3. `@response_handler` 签名固定为 `(self, original_request, response, ctx)`。
4. `WorkflowExecutor` 不会推断子图输出类型，构建时会有 warning；插件应在 Manifest 声明输出类型。
5. `allow_direct_output` 与 `propagate_request` 两个开关决定"串联/终点"和"门禁是否可见"，必须由 SDK 显式建模，不能靠默认值。

### A.3 依赖基线（同日）

| 项 | 改前 | 改后 |
|---|---|---|
| API 镜像 | 2.05 GB | 452 MB |
| 安装包数 | 219 | 33 |
| `agent-framework-*` 包 | 31 | 1（core） |
| `import agent_framework` | — | 28 ms，无 .NET 依赖 |

### A.4 PoC-03：事件映射（`scripts/poc/maf_event_mapping_poc.py`）

期望：只靠产品事件就能画出父图与插件内部拓扑。

结果：

- 产品事件映射本身成立：`superstep_*` → `phase.*`、`executor_invoked/completed` → `node.started/completed`、`request_info` → `approval.required`，字段可覆盖 UI 需要。
- **但父图事件流只包含 `WorkflowExecutor` 边界节点**（`parent.intake`、`plugin.idea`、`plugin.research`），子图内部的 `idea.seed` / 三个 critic / `research.gate` 一律不可见。
- 结论：**插件内部可观测性不能依赖 MAF 事件外泄**。两条路：
  1. 平台持有插件的图描述（Spec），由平台构建图并给每个节点套一层上报 executor（本方案选定）；
  2. 插件在 executor 内主动向注入的 sink 上报（SDK 提供基类）。
- 这条直接支撑 §3.3 硬约束 3：Spec 归平台，不是架构洁癖，而是可观测性的前提。

### A.5 PoC-05：声明式与可视化（`scripts/poc/maf_declarative_viz_poc.py`）

| 项 | 结果 |
|---|---|
| 图导出 | ✅ `to_dict()` 给出 executors / edge_groups / start；`WorkflowViz.to_mermaid()` 生成带 fan-in 汇合点的 mermaid，可直接转 React Flow |
| 字面量 YAML | ✅ `kind: Workflow` + `SetVariable`/`SendActivity` 可编译并执行，输出 `idea brief ready` |
| 表达式 YAML | ❌ `=Local.Idea` 报 `PowerFx is not available (dotnet runtime not installed)` |
| 条件分支 YAML | ⚠️ 图能编译出来（`check_flag_eval`/`check_flag_else_pass`），但 `condition` 求值同样需要 PowerFx，运行即失败 |

结论：

1. **声明式 YAML 不设为 ARP 的主格式**：它的表达式层依赖 .NET + PowerFx，与 §8 的"瘦镜像、无 .NET"直接冲突。
2. 平台自建 Workflow Spec（§3.3），编译到 MAF Python 图 API；declarative YAML 仅作为可选的导入/导出格式，且只承诺字面量能力。
3. 图形化编辑器（Phase 4）的输出目标是**ARP Spec**，不是 MAF YAML；两者之间可做无损度有限的转换。

### A.6 Phase 1 起步（同日）

依据 A.4 的结论，Phase 1 第一块实现为 **Spec + 编译器**（`core/workflow_spec.py`、`core/spec_compiler.py`）：平台按 Spec 构建图、给每个节点套上报层，从根上解决"子图内部不可见"的问题。测试见 `tests/test_workflow_spec.py`、`tests/test_spec_compiler.py`。
