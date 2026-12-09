# ARP-Lite V0.1

课程用最小多智能体科研平台。平台负责流程、契约、状态、Artifact、Revision 路由和 Benchmark；
四个学生团队只需实现 `modules/{idea,research,writing,review}/module.py`。

- 规范：`ARP-Lite-V0.1-最小开发框架技术规范与-Starter-Kit-目录设计.md`
- 技术栈：Python 3.12 + Pydantic v2 + 本地文件（JSON/JSONL）+ 可选 Microsoft Agent Framework
- 运行形态：CLI（无 Web、无数据库、无分布式队列）

## 1. 五分钟跑通

```bash
cd autonomous-research-platform-lite
cp .env.example .env            # 填入 MODEL_API_KEY
bash scripts/setup.sh

# 离线自检（不调用真实模型）
python -m arp_lite.cli doctor

# 真实模型探测
python -m arp_lite.cli doctor --with-model

# 四模块 Mock 闭环（含 Major Revision -> RESEARCH 重跑 -> 复审 Accept）
python -m arp_lite.cli pipeline --project-id demo1 \
  --mock-modules IDEA,RESEARCH,WRITING,REVIEW

# 查看状态、事件、文件
python -m arp_lite.cli status --project-id demo1
python -m arp_lite.cli events --project-id demo1 --limit 10
python -m arp_lite.cli artifacts --project-id demo1

# Benchmark
python -m arp_lite.cli benchmark list
python -m arp_lite.cli benchmark run --algorithm double_q_learning --steps 3000 --seeds 0,1,2

# 平台验收（C001–C016 对应的检查）
python -m arp_lite.cli evaluate contract --module IDEA
python -m arp_lite.cli evaluate pipeline

# 可视化报告：生成单文件 HTML，双击即可看（无需起服务）
python -m arp_lite.cli report --project-id demo1 --out reports/demo1.html
```

## 2. 目录

```text
src/arp_lite/
  core/          contracts.py（唯一契约来源）、context.py、events.py、config.py、exceptions.py
  runtime/       maf_adapter.py、model_gateway.py、tool_registry.py、module_runner.py
  orchestration/ orchestrator.py、module_registry.py、state_machine.py、revision_router.py、approval.py
  storage/       artifact_store.py、state_store.py、event_store.py
  benchmarks/    q_learning/{environment,algorithms,metrics,runner}.py
  evaluation/    contract_validator.py、module_evaluator.py、pipeline_evaluator.py
  platform.py    组件装配（CLI 与验收共用）
modules/{idea,research,writing,review}/   学生实现区
configs/         default.yaml、models.yaml、revision_rules.yaml
tests/           unit / contract / integration / e2e
```

运行产物（不入库）：`data/artifacts/{project}/{artifact}/v{n}/`、`data/state/projects/{project}/`、`data/logs/{project}/`。

## 3. 模块契约（学生必须遵守）

```python
class ResearchModule(Protocol):
    @property
    def manifest(self) -> ModuleManifest: ...
    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult: ...
```

- 输入输出全部是 `core/contracts.py` 中的 Pydantic 模型；模块之间只传 `ArtifactRef`。
- 只能通过 `context.artifacts` 读写文件、`context.events` 发事件、`context.tools` 调工具、`context.models` 取模型客户端。
- 不得修改平台状态、不得直接写 `data/`、不得执行任意 Shell。
- `ModuleResult.status=needs_revision` 时，必须给出 `RevisionTask`（含 `target_module`、`acceptance_criteria`）。

## 4. 两级编排

- 模块内部：学生用 MAF `WorkflowBuilder` 构建（Concurrent / Fan-in / Conditional / Handoff 等）。
  平台默认使用进程内顺序执行器，设置 `ARP_USE_MAF=1` 且安装 `agent-framework` 后切到真实 MAF 路径。
- 平台级：`orchestration/orchestrator.py` 用显式状态机推进 `IDEA → RESEARCH → WRITING → REVIEW`，
  处理人工确认点、Revision 路由与最大轮次。

## 5. 模型接入

当前基线（OpenCode Go 订阅）：

```yaml
provider: openai-compatible
base_url: https://opencode.ai/inference/go/v1
model: deepseek-v4.1-flash
```

要点：

- Go 订阅与 Zen 按量计费是不同端点，用 `/zen/v1` 会返回「balance is empty」的 402。
- 该网关对 HTTP/2 会断流，客户端必须走 HTTP/1.1（Python `urllib` 默认即 HTTP/1.1）。
- 只使用 DeepSeek Flash 系列；其它模型未授权。
- `provider: mock` 可完全离线跑通全部测试与 Mock 闭环。

## 6. Docker 与部署形态

当前有两种跑法，代码与数据格式一致：

| 形态 | 位置 | 说明 |
|---|---|---|
| uv 直接运行 | enine `/data1/zhanglihua/arp-lite` | 无 Docker 权限时用，功能完整 |
| Docker 镜像 | Ubuntu 主机 `~/project/arp-lite`（`ssh lab`） | 镜像 `arp-lite:0.1.0`（219 MB），已跑通 doctor / 闭环 / 测试 |

```bash
# Ubuntu 主机
ssh lab && cd ~/project/arp-lite
docker build -t arp-lite:0.1.0 .
docker run --rm --env-file .env -v "$PWD/data:/app/data" arp-lite:0.1.0 doctor --with-model

# 只读控制台（容器常驻，仅绑 127.0.0.1:8000）
docker run -d --name arp-console --restart unless-stopped \
  -p 127.0.0.1:8000:8000 --env-file .env -v "$PWD/data:/app/data" \
  arp-lite:0.1.0 serve --host 0.0.0.0 --port 8000
# Windows 上：ssh -L 8000:127.0.0.1:8000 lab → http://127.0.0.1:8000
```

镜像归档在 Ubuntu 主机 `~/project/arp-lite/arp-lite-0.1.0.tar`（51 MB），
等 enine 有 docker 权限后 `docker load` 即可直接用。
详见 `docs/Ubuntu主机部署.md`。


## 7. 与规范文档的差异

| 项 | 规范 | 实现 | 原因 |
|---|---|---|---|
| 状态目录 | `data/projects/` | `data/state/projects/` | 与 `ARP_STATE_DIR` 对齐，避免 data 根目录混杂 |
| MAF | 必须使用 | 适配层默认离线执行器，`ARP_USE_MAF=1` 切真实 MAF | P0 前保证契约与流程可测；真实 MAF 需在锁版环境验证 |
| 平台装配 | 未单列 | 新增 `platform.py` | 避免 CLI 与验收脚本各自重复装配 |
| Benchmark 位置 | 根目录 `benchmarks/` | `src/arp_lite/benchmarks/` | 可直接被平台 import，避免 sys.path 技巧 |

## 8. 当前状态

平台侧（已完成并验证）：

- 47 个测试全绿：契约、状态机、Artifact 版本、路由、超时/异常、Mock 闭环、Benchmark、验收工具。
- 服务器 `/data1/zhanglihua/arp-lite` 已部署并跑通：`doctor`、`verify_model`（7/7）、Mock 闭环、Benchmark、pytest。
- 模型链路已验证：OpenCode Go + `deepseek-v4.1-flash`，文本 / 多轮 / JSON / Function Calling / Streaming 全部通过。
- 人工裁决入口：项目停在 `HUMAN_DECISION` 时可用 `arp-lite resolve --decision accept|reject` 收尾。

学生模块（已给出可运行的参考实现，供各组替换）：

| 模块 | 内部 Agent | 产物 |
|---|---|---|
| IDEA | 文献线索 ×2（并行）→ 创新性审计 → 反方质疑 → 方案优化 | IDEA_DOSSIER、IDEA_ASSESSMENT |
| RESEARCH | 实验规划 → 多噪声档 Benchmark 真实执行 → 结果分析 → 方法撰写 | RESEARCH_PACKAGE、METHOD、EXPERIMENT_CONFIG、SOURCE_CODE、RAW_DATA、RESULT_TABLE |
| WRITING | 大纲 → 正文 → 论断-证据核查 → 来源表（修改轮追加 Revision Response） | MANUSCRIPT、CLAIM_LEDGER、REFERENCES、REVISION_REPORT |
| REVIEW | 三位审稿人（方法/实验/写作，并行）→ 主编汇总 → RevisionTask | REVIEW_REPORT、REVIEW_DECISION |

真实案例：`case_studies/qlearning_noise_bias/`（三轮评审 + 人工裁决的完整轨迹），
说明见 `case_studies/README.md`。

未完成：

- 模块内部编排：`runtime/maf_adapter.py` 已打通真实 MAF（`scripts/verify_maf.py`、
  `scripts/verify_maf_adapter.py` 在服务器上通过，WRITING 模块的三段流程已跑
  `backend=agent_framework`），但 IDEA / RESEARCH / REVIEW 仍用 asyncio 直接编排。
  学生可按 WRITING 的写法逐个替换。
- Docker 镜像构建：服务器账号不在 `docker` 组，需要一次 `sudo usermod -aG docker zhanglihua`。

```bash
# 真实 MAF 自检（服务器已装 agent-framework 1.26.0）
ARP_USE_MAF=1 uv run python scripts/verify_maf.py
uv run python scripts/verify_maf_adapter.py
```



