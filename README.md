# Agentic Workflow Platform (ARP-Lite)

插件化多智能体科研平台：**Stable Core + 可插拔科研能力 + 统一 Web 工作台**。
本仓库是 2026-12 课程项目的完整快照，包含可运行平台（V0.2/M1）、早期 CLI 版本（V0.1）与全部设计文档。

> 平台用途是“辅助科研人员按高水平期刊标准组织和验证工作”，不承诺自动产出可录用论文。

## 仓库内容

```
apps/web             React + Tailwind 前端（Workspace / Editor / 插件页，SSE 实时）
apps/api             FastAPI：项目、运行、审批、事件 SSE、Artifact、Revision、插件
core/                契约、插件注册表与运行时、编排器、Artifact Store、事件、Runner 客户端
plugins/             arp.idea / arp.research / arp.writing / arp.review 四个科研插件
runners/             独立 Experiment Runner（白名单脚本 + 超时 + 幂等）
benchmark/           两阶段 MDP 基准（Q-learning vs Double Q-learning）
corpus/              教师语料（检索边界：只允许语料内检索）
configs/             修订路由表
deployment/          Dockerfile 与 docker compose（Postgres + API + Runner + Web）
tests/               契约测试 + 端到端测试
docs/                设计文档、部署指南、前端说明、截图
legacy/arp-lite-v0.1 早期的 CLI 版最小框架（JSON 状态 + 本地文件 + Mock 四模块）
```

## 平台能力（当前版本）

- **四个可插拔科研插件**：Manifest 声明能力/权限/UI 贡献，注册时校验，支持启停与热重载；
- **完整科研闭环**：IDEA 核查 → 人工确认 → RESEARCH（真实实验）→ 确认 → WRITING → REVIEW →
  Revision 任务路由 → 返工 → 复审 → 终审；
- **可追溯产物**：Artifact 版本链 + SHA256 + 血缘，支持人工编辑与按 `## 小节` 定向重写；
- **实时可视化**：harness 风格工作区（执行流 / 阶段进度 / 底部操作条），SSE 推送事件；
- **实验执行**：RESEARCH 插件不直接跑代码，通过独立 Runner 提交 `ExperimentSpec`（幂等键防重）；
- **评测**：Q-learning Maximization Bias 基准，输出最优动作率、过估计偏差与理论值对照。

![workspace](reports/ui_v4_workspace.png)

## MAF 多 Agent 工作流（实验入口）

在 Workspace 里直接写下 Idea，后端用 Microsoft Agent Framework（`agent-framework==1.27.0`）
建 3 个专业 Agent（文献定位 / 方法可行性 / 风险与贡献）**并行**分析，再由综合 Agent 汇总，
产出 `idea_brief` 产物进入 Research Editor（可编辑、可按小节定向重写、保留版本链）。

- 入口：Workspace 顶部「多 Agent 工作流」卡片 → 填 Idea → 点「并行分析」
- 事件：`GET /api/v1/runs/{maf_run_id}/events/stream`（复用现有 SSE 与事件表）
- 接口：`POST /api/v1/projects/{id}/maf-runs`、`GET /api/v1/maf-runs/{id}`、`GET /api/v1/maf-runtime`
- 自检：`GET /healthz` 返回 `maf_version` 与 `maf_agents`

与四阶段科研闭环（IDEA → RESEARCH → WRITING → REVIEW）相互独立，不影响原有审批门禁。
详见 [docs/MAF-多Agent工作流.md](docs/MAF-多Agent工作流.md)。

![maf](docs/screenshots/03-maf-completed.png)

## 快速开始

```bash
cp .env.example .env          # 选择 mock 或填入真实模型 Key
docker compose --env-file .env -f deployment/compose.yaml build
docker compose --env-file .env -f deployment/compose.yaml up -d
curl -s http://127.0.0.1:8001/healthz
```

- Web：`http://127.0.0.1:8000`（`/api` 同源反代）
- API 直连：`http://127.0.0.1:8001`（Swagger `/docs`）

> 宿主端口默认只绑 `127.0.0.1`；远程访问请用 SSH 隧道：
> `ssh -L 8000:127.0.0.1:8000 -L 8001:127.0.0.1:8001 <host>`

## 文档索引

| 文档 | 内容 |
|---|---|
| [docs/specs/01-…V2.0](docs/specs/01-ARP-Lite-Agentic-Workflow-Platform-产品定位与总体架构设计-V2.0.md) | 产品定位与总体架构 |
| [docs/specs/02-…V1.0](docs/specs/02-ARP-Lite-通用Plugin-SDK与Capability-Contract规范-V1.0.md) | 通用 Plugin SDK 与 Capability Contract |
| [docs/specs/03-…V1.0](docs/specs/03-ARP-Lite-通用Workflow-Engine与可视化编排设计-V1.0.md) | Workflow Engine 与可视化编排 |
| [docs/specs/04-…V2.0](docs/specs/04-ARP-Lite-多智能体科研平台课后作业任务书-V2.0.md) | 课后作业任务书 V2.0 |
| [docs/specs/ARP-Lite-契约冻结…V0.1](docs/specs/ARP-Lite-契约冻结与缺口补全-V0.1.md) | 接口契约（Manifest / Artifact / Runner / Checkpoint 等） |
| [docs/specs/ARP-Lite-V0.1-插件化…V1.0](docs/specs/ARP-Lite-V0.1-插件化自动科研平台总体架构与开发规范-V1.0.md) | 插件化架构规范 |
| [docs/specs/ARP-Lite-多智能体…V1.1](docs/specs/ARP-Lite-多智能体科研平台课后作业任务书-V1.1.md) | 作业任务书 V1.1 |
| [docs/PLATFORM-README.md](docs/PLATFORM-README.md) | 平台实现说明（接口、模块、测试） |
| [docs/部署与验证.md](docs/部署与验证.md) | Docker 部署与真实验证记录 |
| [docs/前端设计说明.md](docs/前端设计说明.md) | 前端选型、页面结构与借鉴来源 |
| [docs/整体设计说明-旧版](docs/specs/基于%20Microsoft%20Agent%20Framework%20的多智能体科研平台总体架构与开发规范.txt) | 早期 V1.0 单平台规范 |
| [legacy/arp-lite-v0.1](legacy/arp-lite-v0.1/README.md) | 早期 CLI 版最小框架 |

## 测试

```bash
python -m pip install -e ".[dev]"
python -m pytest -q        # 契约 + 端到端（mock 模式，无需真实模型）
```

## 已知边界（Roadmap）

- Experiment Runner 目前是白名单子进程 + 超时，尚未做容器级隔离（契约 §7.5 要求）；
- 单用户、无鉴权，多人使用需登录与项目隔离；
- 插件热重载覆盖单模块；多文件插件需版本化安装目录；
- 前端尚未接入 trace 树与 token/成本面板。

## 说明

仓库内的 `.env.example` 只有占位符；真实模型 Key 不会入库。
`deployment/compose.yaml` 中的 `POSTGRES_PASSWORD: arp` 仅用于本地演示，请勿用于生产。
