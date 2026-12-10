# ARP-Lite 插件化平台（M1 垂直切片）

按《ARP-Lite-契约冻结与缺口补全-V0.1.md》实现的插件化自动科研平台一期：
Stable Core + 四个可替换插件 + React Workspace/Editor + 独立 Experiment Runner。

## 快速开始（Ubuntu 主机）

```bash
cd ~/project/arp-lite-platform
cp .env.example .env        # 可选：填模型 Key 后把 ARP_LLM_MODE 改成 real
docker compose -f deployment/compose.yaml build
docker compose -f deployment/compose.yaml up -d
docker compose -f deployment/compose.yaml ps
curl -s http://127.0.0.1:8001/healthz
```

访问（主机端口只绑 127.0.0.1，需要隧道）：

```bash
ssh -L 8000:127.0.0.1:8000 -L 8001:127.0.0.1:8001 lab
# 浏览器打开 http://127.0.0.1:8000        （Web 界面，/api 同源）
# Swagger：http://127.0.0.1:8001/docs    （API 直连端口）
```

## 架构

```text
apps/web          React Workspace + Research Editor（Vite 构建，nginx 托管）
apps/api          FastAPI：项目/运行/审批/事件 SSE/Artifact/Revision/插件
core/             contracts、registry、runtime、orchestrator、artifact、events、runner client
plugins/          arp.idea / arp.research / arp.writing / arp.review（Manifest + Protocol 实现）
runners/          Experiment Runner（白名单脚本 + 超时；M5 换容器隔离）
benchmark/        两阶段 MDP，Q-learning vs Double Q-learning
corpus/           教师语料（检索边界：只允许在此语料内检索）
configs/          revision_rules.yaml
tests/            契约测试 + 端到端测试
```

## 一期已实现（对应契约冻结条目）

| 条目 | 状态 |
|---|---|
| §1.1 插件/阶段映射 | 平台、DB、事件统一用 `plugin_id`，`stage` 枚举一一映射 |
| §2 Manifest 校验 | 启动时校验 ID/API 版本/能力/权限，失败置 INVALID |
| §3 PluginRequest/Result | Pydantic 契约 + 平台侧一致性校验 |
| §4 ArtifactRef/状态机 | 版本 int、`artifact://` URI、安全相对路径、DRAFT→APPROVED |
| §5 RevisionTask | 五态、路由表校验、返工后置 RESOLVED |
| §6 UI Contribution | 四个插件声明 artifact_types/renderers/actions，校验通过 |
| §7 Runner 协议 | 独立服务、ExperimentSpec、幂等键、结果结构 |
| §8 Checkpoint | M1 以阶段边界恢复；`CheckpointRef` 契约已定义，插件级 resume 待 M2 |
| §9 版本兼容 | `plugin_api_version` 强校验；历史 Run 绑定插件版本（stage_runs 记录） |
| §11 事件/SSE | 事件落库 + `/events/stream` SSE + 轮询兜底 |
| §12 状态机 | 全量 RunStatus 枚举 + 迁移表 + 审批门禁 |

## 明确未做（M2+）

- 插件级 Checkpoint/Resume（当前以阶段边界重放）；
- Experiment Runner 的容器隔离（M1 为白名单子进程 + 超时，接口已按契约预留）；
- 文件上传与 PDF 解析、语料 embedding 检索（当前语料为关键词检索）；
- 多用户与权限（单用户内网演示）。

## 验证状态（2026-12-09，Ubuntu 主机）

| 项 | 结果 |
|---|---|
| 本地测试 | 14 passed（契约 10 + 端到端 4） |
| Docker Compose | `postgres / api / runner / web` 四服务全部 Up，web 200 |
| Mock 模式闭环 | COMPLETED：6 次阶段执行、21 个 Artifact、1 个 Revision（RESOLVED）、3 次审批 |
| **真实模型闭环** | **COMPLETED**：8 次阶段执行（含一轮 Revision 重跑）、26 个 Artifact、1 轮修改、3 次审批 |
| 插件注册 | 4/4 ACTIVE，invalid 为空 |
| 访问 | 宿主 `127.0.0.1:8000`（web + /api 同源）、`127.0.0.1:8001`（API 直连），需 SSH 隧道 |

真实模型运行的证据见 `docs/运行证据-真实模型.md`（含产物清单、修改任务、IDEA 审计报告与稿件片段）。

## 测试

```bash
python -m pytest -q
```

- `tests/test_contracts.py`：Manifest/ArtifactRef/PluginResult/RevisionTask 校验；
- `tests/test_api_e2e.py`：创建项目 → 启动 → 三级审批 → Revision → Re-review → COMPLETED，
  并校验产物、修改任务、事件流。

## 前端（V0.2，shadcn/ui 风格）

- 技术：React 18 + TypeScript + Vite + **Tailwind CSS** + 自持 shadcn 风格组件（Button/Card/Badge/Table/Progress/Skeleton/EmptyState）
- 文档渲染：react-markdown + remark-gfm（论文 Markdown 直接渲染，含公式块与表格）
- 图表：recharts（过估计偏差、最优动作率、理论偏差对照）
- 路由：hash 路由（`#/project/:id`、`#/project/:id/editor/:artifactId`），可刷新、可分享
- 截图：`reports/ui_v2_home.png`、`reports/ui_v2_workspace.png`、`reports/ui_v2_editor_manuscript.png`、`reports/ui_v2_editor_chart.png`
- 插件动作：`#/plugins` 页可对选中项目执行 Manifest 声明的 action（启动核查 / 确认实验 / 要求修改 / 处理审稿）\n- 实时事件：工作区使用 SSE（`/runs/{id}/events/stream`），断线自动回退轮询\n- 章节编辑：Editor 支持人工编辑生成新版本、按 `## 小节` 定向重写（真实模型）\n- 插件管理：`#/plugins` 支持启停与热重载（`/plugins/{id}/enable|disable|reload`）\n- 设计说明与借鉴来源：`docs/前端设计说明.md`