# MAF 多 Agent 工作流（实验）

用当前 MAF（Microsoft Agent Framework，`agent-framework==1.27.0`）在平台里加了一条
**可由现有前端触发**的多 Agent 工作流：Workspace 输入 Idea → 3 个专业 Agent 并行 → 综合 Agent 汇总
→ 落成 `idea_brief` 产物 → Research Editor 查看与编辑。

这是实验特性，与四阶段科研闭环（IDEA → RESEARCH → WRITING → REVIEW）并列且互不影响。

## 验收对照

| 验收项 | 实现位置 | 实测证据 |
|---|---|---|
| 用户从 Workspace 输入 Idea | `apps/web/src/components/MafPanel.tsx` 输入框 + 「并行分析」按钮 | `docs/screenshots/01-workspace-idea.png` |
| 后端用 MAF 建 ≥3 个专业 Agent | `core/maf_workflow.py`：`Agent(client=..., instructions=...)` × 3 + 1 汇总 | `GET /api/v1/maf-runtime` 返回 4 个 Agent；`/healthz` 返回 `maf_agents: 4` |
| Agent 完成一次并行协作 | 三路 `asyncio.gather`，每路把同步 HTTP 丢线程池 | 三路 13.8/10.7/10.4 s，并行墙钟 13.8 s（串行需 35.0 s） |
| 前端实时看到执行状态 | `agent.status` 事件 → 现有 SSE → 卡片实时变色 + 计时 | `docs/screenshots/02-maf-running.png`、`03-maf-completed.png` |
| 生成可在 Editor 查看和编辑的 Artifact | `artifact_type=idea_brief`，Markdown 带 4 个 `##` 小节 | `docs/screenshots/04-editor.png`、`05-editor-v2.png` |

## 数据流

```text
Workspace(MafPanel)
  └─ POST /api/v1/projects/{pid}/maf-runs {idea}
       └─ MafIdeaWorkflow.start()  →  maf_runs 表(RUNNING) + run.started
            └─ 后台线程 asyncio.run(_execute)
                 ├─ agent.literature ─┐
                 ├─ agent.method     ─┼─ asyncio.gather（真并行）
                 └─ agent.risk       ─┘        ↓ agent.status 事件
                      └─ agent.synthesis（读三份结果）→ Markdown
                           └─ ArtifactStore.put_text(idea_brief) → artifact.created
                                └─ run.completed（附 parallel_ms / synthesis_ms / total_ms）
```

模型调用统一走既有 `ModelGateway`：`GatewayChatClient(BaseChatClient)` 只实现
`_inner_get_response`，把 MAF 的 `Message` 压平成提示词，`options["instructions"]` 作为 system，
因此 mock 模式与真实模型模式都能跑。不引入第二套模型配置。

## 事件契约

| 事件 | 触发点 | payload 关键字段 |
|---|---|---|
| `run.started` | 工作流启动 | `workflow`、`maf_version`、`parallelism` |
| `agent.status` | 每个 Agent 状态变化 | `agent_id`、`status`（QUEUED/RUNNING/COMPLETED/FAILED）、`latency_ms`、`preview` |
| `stage.started/completed` | 并行段开始/结束 | `stage=MAF_PARALLEL`、`wall_ms` |
| `artifact.created` | 产物入库 | `artifact_id`、`artifact_type=idea_brief`、`version` |
| `run.completed` / `run.failed` | 结束 | `artifact_id`、`total_ms`、`error` |

事件仍写 `workflow_events` 表，前端沿用 `/api/v1/runs/{run_id}/events/stream`，
所以 SSE 通道、断线兜底轮询、事件时间线都不需要新增实现。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/projects/{project_id}/maf-runs` | 启动一次工作流（同项目并发运行返回 409） |
| GET | `/api/v1/projects/{project_id}/maf-runs` | 该项目的历史运行 |
| GET | `/api/v1/maf-runs/{maf_run_id}` | 单次运行快照（含 4 个 Agent 状态） |
| GET | `/api/v1/maf-runtime` | MAF 版本与 Agent 花名册 |
| GET | `/healthz` | 增加 `maf_version`、`maf_agents` |

## 实测（2026-12-10，Ubuntu 主机，真实模型）

- 模型：`deepseek-v4.1-flash`（opencode 网关，`ARP_LLM_MODE=real`）
- 三路并行：13.8 s / 10.7 s / 10.4 s，**并行墙钟 13.8 s**；若串行需 35.0 s
- 汇总：17.4 s；整条链路 31.2 s
- 产物：`idea_brief` v1，约 5.5 KB，4 个 `##` 小节；在 Editor 编辑后成为 v2（`arp.user`）
- 事件：单次运行 20 帧 SSE，时间戳连续、无丢失

## 复现

```bash
cd ~/project/arp-lite-platform
docker compose --env-file .env -f deployment/compose.yaml build api web
docker compose --env-file .env -f deployment/compose.yaml up -d api web
curl -s http://127.0.0.1:8001/healthz          # 看到 maf_version / maf_agents

# 命令行验证（可选）
curl -s -X POST http://127.0.0.1:8001/api/v1/projects \
  -H 'Content-Type: application/json' \
  -d '{"name":"MAF 手测","idea":"","background":""}'
curl -s -X POST http://127.0.0.1:8001/api/v1/projects/<pid>/maf-runs \
  -H 'Content-Type: application/json' \
  -d '{"idea":"用多智能体并行完成论文复现"}'

# 单元测试（mock，无需模型）
PYTHONPATH=. python -m pytest tests/test_maf_workflow.py -q
```

## 边界

- 不接四阶段门禁：本工作流是独立入口，产物不进入 RESEARCH/WRITING 的下游输入。
- Agent 无工具调用：只做一轮推理，`BaseChatClient` 未实现 function invoking（MAF 会打印提示，不影响运行）。
- 未统计 token 与成本；`latency_ms` 是墙钟，不是模型内部耗时。
- 单次运行只支持一个 Idea；并发同名项目由 409 拦截。
