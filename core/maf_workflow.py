"""MAF（Microsoft Agent Framework）多 Agent 工作流。

一次最小可验收的协作：三个专业 Agent 并行分析同一个 Idea，
再由一个综合 Agent 汇总，产出可在 Research Editor 查看与编辑的 Markdown 产物。

与平台其它部分的关系：
- 不改变既有四阶段科研闭环（IDEA → RESEARCH → WRITING → REVIEW）；
- 复用平台的模型网关、事件总线与 Artifact Store，因此前端 SSE 与 Editor 无需另建通道。
"""

from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass
from typing import Any

from agent_framework import Agent, BaseChatClient, ChatResponse, Message

from core.contracts import new_id
from core.db import MafRunRow, utcnow
from core.events import EventBus

try:  # 记录实际使用的 MAF 版本，验收时可直接读出
    import agent_framework as _maf_module

    MAF_VERSION = getattr(_maf_module, "__version__", "unknown")
except Exception:  # noqa: BLE001 - 版本号缺失不影响运行
    MAF_VERSION = "unknown"

PLUGIN_ID = "arp.maf"
ARTIFACT_TYPE = "idea_brief"
STAGE = "IDEA"

STATUS_QUEUED = "QUEUED"
STATUS_RUNNING = "RUNNING"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"


# --------------------------------------------------------------------------- Agent 角色
@dataclass(frozen=True)
class AgentSpec:
    """一个专业 Agent 的静态定义；前端据此先渲染出卡片。"""

    agent_id: str
    name: str
    role: str
    instructions: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "role": self.role,
            "status": STATUS_QUEUED,
            "latency_ms": 0,
            "preview": "",
            "error": "",
        }


PARALLEL_AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec(
        agent_id="agent.literature",
        name="文献定位 Agent",
        role="literature",
        instructions=(
            "你是科研文献定位专家。给定一个研究想法，判断它属于哪个研究脉络，"
            "指出最需要对齐的 3 个方向与可用的检索式。"
            "只输出 4 句以内的中文判断，不要列参考文献，不要编造论文标题或作者。"
        ),
    ),
    AgentSpec(
        agent_id="agent.method",
        name="方法可行性 Agent",
        role="method",
        instructions=(
            "你是实验方法评审专家。给定一个研究想法，判断技术路线是否可行："
            "需要什么数据与算力、最小可验证实验怎么设计、用什么指标衡量。"
            "只输出 4 句以内的中文判断，给出可执行的最小实验，不要泛泛而谈。"
        ),
    ),
    AgentSpec(
        agent_id="agent.risk",
        name="风险与贡献 Agent",
        role="risk",
        instructions=(
            "你是科研风险与贡献评估专家。给定一个研究想法，指出新颖性来源、"
            "最可能失败的环节、以及可复现性/伦理上的注意事项。"
            "只输出 4 句以内的中文判断，直接说风险，不要客套。"
        ),
    ),
)

SYNTHESIS_AGENT = AgentSpec(
    agent_id="agent.synthesis",
    name="综合 Agent",
    role="synthesis",
    instructions=(
        "你是课题组的综合执笔人。你会收到同一个研究想法的三份并行评审意见，"
        "请把它们整合成一份不留重复、彼此不矛盾的简报。"
        "严格按下面的 Markdown 结构输出，且只输出这个结构，不要额外解释：\n"
        "## 研究定位\n（2-3 句）\n"
        "## 综合建议\n（3-4 句，吸收三份意见中最关键的部分）\n"
        "## 下一步实验计划\n（3 条可执行的步骤，每条一行，用 1. 2. 3. 编号）\n"
        "不得编造具体论文、数字或实验结果。"
    ),
)


# --------------------------------------------------------------------------- 模型适配
class GatewayChatClient(BaseChatClient):
    """把平台 Model Gateway 适配成 MAF 的 ChatClient。

    MAF 的 Agent 只依赖 `get_response`；这里实现非流式的 `_inner_get_response`，
    真正的 HTTP 调用交给 `ModelGateway`（因此 mock/real 两种模式都能跑）。
    """

    def __init__(self, gateway: Any, *, model_name: str = "") -> None:
        super().__init__()
        self._gateway = gateway
        self._model_name = model_name

    async def _inner_get_response(
        self,
        *,
        messages: Any,
        stream: bool = False,
        options: Any = None,
        **kwargs: Any,
    ) -> ChatResponse:
        system, prompt = _flatten_messages(messages)
        # MAF 把 Agent 的 instructions 放在 options["instructions"]（不是 system 消息）
        if not system and isinstance(options, dict):
            system = str(options.get("instructions") or "")
        text = await asyncio.to_thread(self._gateway.complete, prompt, system=system)
        return ChatResponse(
            messages=[Message("assistant", [text or ""])],
            model=self._model_name or None,
            finish_reason="stop",
        )


def _flatten_messages(messages: Any) -> tuple[str, str]:
    """把 MAF 的 Message 序列拆成 (system, user prompt)。"""
    system_parts: list[str] = []
    user_parts: list[str] = []
    for message in messages or []:
        role = str(getattr(message, "role", "") or "")
        text = getattr(message, "text", None)
        if text is None:
            text = str(message)
        if role == "system":
            system_parts.append(str(text))
        else:
            user_parts.append(str(text))
    return "\n".join(system_parts), "\n".join(user_parts)


# --------------------------------------------------------------------------- 工作流
class MafIdeaWorkflow:
    """三路并行 + 一路汇总的 MAF 工作流，事件与产物都落到平台既有基础设施。"""

    def __init__(
        self,
        *,
        session_factory: Any,
        events: EventBus,
        artifact_store: Any,
        gateway: Any,
        model_name: str = "",
    ) -> None:
        self.session_factory = session_factory
        self.events = events
        self.artifact_store = artifact_store
        self.gateway = gateway
        self.model_name = model_name

    # ------------------------------------------------------------------ 对外
    def roster(self) -> list[dict[str, Any]]:
        """UI 先拿到的 Agent 花名册（与运行时一致）。"""
        return [spec.to_dict() for spec in (*PARALLEL_AGENTS, SYNTHESIS_AGENT)]

    def start(self, project_id: str, idea: str, background: str = "") -> dict[str, Any]:
        run_id = new_id("mafrun")
        agents = self.roster()
        with self.session_factory() as session:
            session.add(
                MafRunRow(
                    id=run_id,
                    project_id=project_id,
                    idea=idea,
                    background=background,
                    status=STATUS_RUNNING,
                    artifact_id="",
                    agents_json=agents,
                    error="",
                    created_at=utcnow(),
                    updated_at=utcnow(),
                )
            )
            session.commit()

        self.events.emit(
            "run.started",
            project_id=project_id,
            run_id=run_id,
            stage=STAGE,
            plugin_id=PLUGIN_ID,
            payload={
                "workflow": "maf.idea_brief",
                "maf_version": MAF_VERSION,
                "agents": [spec.agent_id for spec in PARALLEL_AGENTS],
                "parallelism": len(PARALLEL_AGENTS),
            },
        )
        for spec in (*PARALLEL_AGENTS, SYNTHESIS_AGENT):
            self._emit(
                "agent.status",
                project_id=project_id,
                run_id=run_id,
                agent_id=spec.agent_id,
                payload={
                    "agent_id": spec.agent_id,
                    "name": spec.name,
                    "role": spec.role,
                    "status": STATUS_QUEUED,
                },
            )

        thread = threading.Thread(
            target=self._safe_execute,
            args=(run_id, project_id, idea, background),
            daemon=True,
            name=f"maf-{run_id}",
        )
        thread.start()
        return self.snapshot(run_id) or {}

    def snapshot(self, run_id: str) -> dict[str, Any] | None:
        with self.session_factory() as session:
            row = session.get(MafRunRow, run_id)
            return _row_to_dict(row) if row else None

    def list_for_project(self, project_id: str, limit: int = 20) -> list[dict[str, Any]]:
        from sqlalchemy import select

        with self.session_factory() as session:
            rows = list(
                session.scalars(
                    select(MafRunRow)
                    .where(MafRunRow.project_id == project_id)
                    .order_by(MafRunRow.created_at.desc())
                    .limit(limit)
                )
            )
            return [_row_to_dict(row) for row in rows]

    def latest_for_project(self, project_id: str) -> dict[str, Any] | None:
        runs = self.list_for_project(project_id, limit=1)
        return runs[0] if runs else None

    # ------------------------------------------------------------------ 执行
    def _safe_execute(self, run_id: str, project_id: str, idea: str, background: str) -> None:
        try:
            asyncio.run(self._execute(run_id, project_id, idea, background))
        except Exception as exc:  # noqa: BLE001
            self._fail(run_id, f"{type(exc).__name__}: {exc}")

    async def _execute(self, run_id: str, project_id: str, idea: str, background: str) -> None:
        started = time.perf_counter()
        client = GatewayChatClient(self.gateway, model_name=self.model_name)

        self._emit(
            "stage.started",
            project_id=project_id,
            run_id=run_id,
            payload={
                "stage": "MAF_PARALLEL",
                "agents": [spec.agent_id for spec in PARALLEL_AGENTS],
                "parallel": True,
            },
        )

        # 关键一步：gather 让三个 Agent 真正同时跑（每个 Agent 内部把同步 HTTP 丢线程池）
        outcomes = await asyncio.gather(
            *[
                self._run_one(run_id, project_id, spec, client, idea, background)
                for spec in PARALLEL_AGENTS
            ]
        )
        parallel_ms = int((time.perf_counter() - started) * 1000)
        failed = [item for item in outcomes if item.get("error")]
        if len(failed) == len(outcomes):
            raise RuntimeError("三个并行 Agent 全部失败：" + failed[0]["error"])

        self._emit(
            "stage.completed",
            project_id=project_id,
            run_id=run_id,
            payload={
                "stage": "MAF_PARALLEL",
                "summary": f"{len(outcomes) - len(failed)}/{len(outcomes)} 个专业 Agent 并行完成",
                "wall_ms": parallel_ms,
            },
        )

        synth_text, synth_ms = await self._synthesize(
            run_id, project_id, client, idea, background, outcomes
        )
        markdown = _compose_markdown(idea, outcomes, synth_text, parallel_ms)

        ref = self.artifact_store.put_text(
            project_id=project_id,
            run_id=run_id,
            artifact_type=ARTIFACT_TYPE,
            filename="idea-brief.md",
            content=markdown,
            plugin_id=PLUGIN_ID,
            plugin_version=MAF_VERSION,
            media_type="text/markdown",
        )
        self._emit(
            "artifact.created",
            project_id=project_id,
            run_id=run_id,
            agent_id=SYNTHESIS_AGENT.agent_id,
            payload={
                "artifact_id": ref.artifact_id,
                "artifact_type": ref.artifact_type,
                "version": ref.version,
                "filename": "idea-brief.md",
            },
        )

        total_ms = int((time.perf_counter() - started) * 1000)
        self._finish(run_id, status=STATUS_COMPLETED, artifact_id=ref.artifact_id)
        self._emit(
            "run.completed",
            project_id=project_id,
            run_id=run_id,
            payload={
                "artifact_id": ref.artifact_id,
                "parallel_ms": parallel_ms,
                "synthesis_ms": synth_ms,
                "total_ms": total_ms,
                "agents": len(PARALLEL_AGENTS) + 1,
                "maf_version": MAF_VERSION,
            },
        )

    async def _run_one(
        self,
        run_id: str,
        project_id: str,
        spec: AgentSpec,
        client: GatewayChatClient,
        idea: str,
        background: str,
    ) -> dict[str, Any]:
        agent = Agent(
            client=client,
            id=spec.agent_id,
            name=spec.name,
            description=f"{spec.role} 视角的专业评审 Agent",
            instructions=spec.instructions,
        )
        self._update_agent(run_id, spec.agent_id, status=STATUS_RUNNING)
        self._emit(
            "agent.started",
            project_id=project_id,
            run_id=run_id,
            agent_id=spec.agent_id,
            payload={"agent_id": spec.agent_id, "name": spec.name, "role": spec.role},
        )
        self._emit(
            "agent.status",
            project_id=project_id,
            run_id=run_id,
            agent_id=spec.agent_id,
            payload={
                "agent_id": spec.agent_id,
                "name": spec.name,
                "role": spec.role,
                "status": STATUS_RUNNING,
            },
        )

        started = time.perf_counter()
        prompt = (
            f"研究想法：{idea}\n"
            f"研究背景：{background or '（未提供）'}\n\n"
            f"请以「{spec.name}」的身份，给出你的判断。"
        )
        try:
            response = await agent.run(prompt)
            text = (response.text or "").strip()
            if not text:
                raise RuntimeError("Agent 返回空内容")
            latency = int((time.perf_counter() - started) * 1000)
            preview = text.replace("\n", " ")[:160]
            self._update_agent(
                run_id, spec.agent_id, status=STATUS_COMPLETED, latency_ms=latency, preview=preview
            )
            self._emit(
                "agent.status",
                project_id=project_id,
                run_id=run_id,
                agent_id=spec.agent_id,
                payload={
                    "agent_id": spec.agent_id,
                    "name": spec.name,
                    "role": spec.role,
                    "status": STATUS_COMPLETED,
                    "latency_ms": latency,
                    "preview": preview,
                },
            )
            return {
                "agent_id": spec.agent_id,
                "name": spec.name,
                "role": spec.role,
                "text": text,
                "latency_ms": latency,
                "error": "",
            }
        except Exception as exc:  # noqa: BLE001 - 单个 Agent 失败不拖垮其余
            message = f"{type(exc).__name__}: {exc}"
            self._update_agent(run_id, spec.agent_id, status=STATUS_FAILED, error=message[:300])
            self._emit(
                "agent.status",
                project_id=project_id,
                run_id=run_id,
                agent_id=spec.agent_id,
                payload={
                    "agent_id": spec.agent_id,
                    "name": spec.name,
                    "role": spec.role,
                    "status": STATUS_FAILED,
                    "error": message[:300],
                },
            )
            return {
                "agent_id": spec.agent_id,
                "name": spec.name,
                "role": spec.role,
                "text": "",
                "latency_ms": 0,
                "error": message,
            }

    async def _synthesize(
        self,
        run_id: str,
        project_id: str,
        client: GatewayChatClient,
        idea: str,
        background: str,
        outcomes: list[dict[str, Any]],
    ) -> tuple[str, int]:
        spec = SYNTHESIS_AGENT
        agent = Agent(
            client=client,
            id=spec.agent_id,
            name=spec.name,
            instructions=spec.instructions,
        )
        self._update_agent(run_id, spec.agent_id, status=STATUS_RUNNING)
        self._emit(
            "agent.status",
            project_id=project_id,
            run_id=run_id,
            agent_id=spec.agent_id,
            payload={
                "agent_id": spec.agent_id,
                "name": spec.name,
                "role": spec.role,
                "status": STATUS_RUNNING,
            },
        )
        blocks = [f"【{item['name']}】\n{item['text']}" for item in outcomes if item.get("text")]
        prompt = (
            f"研究想法：{idea}\n"
            f"研究背景：{background or '（未提供）'}\n\n"
            "三份并行评审意见如下：\n\n" + "\n\n".join(blocks) + "\n\n请按指定结构输出综合简报。"
        )
        started = time.perf_counter()
        try:
            response = await agent.run(prompt)
            text = (response.text or "").strip()
            if not text:
                raise RuntimeError("综合 Agent 返回空内容")
            latency = int((time.perf_counter() - started) * 1000)
            preview = text.replace("\n", " ")[:160]
            self._update_agent(
                run_id, spec.agent_id, status=STATUS_COMPLETED, latency_ms=latency, preview=preview
            )
            self._emit(
                "agent.status",
                project_id=project_id,
                run_id=run_id,
                agent_id=spec.agent_id,
                payload={
                    "agent_id": spec.agent_id,
                    "name": spec.name,
                    "role": spec.role,
                    "status": STATUS_COMPLETED,
                    "latency_ms": latency,
                    "preview": preview,
                },
            )
            return text, latency
        except Exception as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"
            self._update_agent(run_id, spec.agent_id, status=STATUS_FAILED, error=message[:300])
            self._emit(
                "agent.status",
                project_id=project_id,
                run_id=run_id,
                agent_id=spec.agent_id,
                payload={
                    "agent_id": spec.agent_id,
                    "name": spec.name,
                    "role": spec.role,
                    "status": STATUS_FAILED,
                    "error": message[:300],
                },
            )
            # 汇总失败不阻断交付：退化为三份并行意见的直接拼接
            fallback = "\n\n".join(blocks) or "（三个 Agent 均未返回内容）"
            return fallback, 0

    # ------------------------------------------------------------------ 状态
    def _emit(
        self,
        event_type: str,
        *,
        project_id: str,
        run_id: str,
        agent_id: str = "",
        payload: dict[str, Any] | None = None,
    ) -> None:
        self.events.emit(
            event_type,
            project_id=project_id,
            run_id=run_id,
            stage=STAGE,
            plugin_id=PLUGIN_ID,
            agent_id=agent_id or None,
            payload=payload or {},
        )

    def _update_agent(self, run_id: str, agent_id: str, **fields: Any) -> None:
        with self.session_factory() as session:
            row = session.get(MafRunRow, run_id)
            if row is None:
                return
            agents = [dict(item) for item in (row.agents_json or [])]
            for item in agents:
                if item.get("agent_id") == agent_id:
                    item.update(fields)
            row.agents_json = agents
            row.updated_at = utcnow()
            session.commit()

    def _finish(self, run_id: str, *, status: str, artifact_id: str = "", error: str = "") -> None:
        with self.session_factory() as session:
            row = session.get(MafRunRow, run_id)
            if row is None:
                return
            row.status = status
            row.artifact_id = artifact_id or row.artifact_id
            row.error = error
            row.updated_at = utcnow()
            session.commit()

    def _fail(self, run_id: str, message: str) -> None:
        with self.session_factory() as session:
            row = session.get(MafRunRow, run_id)
            project_id = row.project_id if row else ""
        self._finish(run_id, status=STATUS_FAILED, error=message[:1000])
        self._emit(
            "run.failed",
            project_id=project_id,
            run_id=run_id,
            payload={"error": message[:500], "maf_version": MAF_VERSION},
        )


# --------------------------------------------------------------------------- 组装
def _row_to_dict(row: MafRunRow) -> dict[str, Any]:
    return {
        "maf_run_id": row.id,
        "project_id": row.project_id,
        "idea": row.idea,
        "background": row.background,
        "status": row.status,
        "artifact_id": row.artifact_id,
        "agents": row.agents_json or [],
        "error": row.error,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "maf_version": MAF_VERSION,
    }


def _section(text: str, heading: str) -> str:
    """取出综合 Agent 输出里某个 `## 小节` 的正文。"""
    collected: list[str] = []
    active = False
    for line in text.splitlines():
        if line.startswith("## "):
            active = line[3:].strip() == heading
            continue
        if active:
            collected.append(line)
    return "\n".join(collected).strip()


def _compose_markdown(
    idea: str,
    outcomes: list[dict[str, Any]],
    synthesis: str,
    parallel_ms: int,
) -> str:
    headline = " ".join(idea.split())[:80] or "未命名想法"
    positioned = _section(synthesis, "研究定位")
    advice = _section(synthesis, "综合建议")
    plan = _section(synthesis, "下一步实验计划")
    if not (positioned or advice or plan):
        positioned = synthesis.strip()

    parts = [
        f"# Idea Brief · {headline}",
        "",
        (
            f"> 由 MAF 多 Agent 工作流生成（agent-framework {MAF_VERSION}）："
            f"{len(PARALLEL_AGENTS)} 个专业 Agent 并行分析（{parallel_ms} ms），"
            f"再由综合 Agent 汇总。所有结论仅基于给出的想法，未经实验验证。"
        ),
        "",
        "## 研究定位",
        positioned or "（综合 Agent 未给出定位）",
        "",
        "## 综合建议",
        advice or "（综合 Agent 未给出建议）",
        "",
        "## 下一步实验计划",
        plan or "（综合 Agent 未给出计划）",
        "",
        "## 并行意见存档",
    ]
    for item in outcomes:
        parts.extend(["", f"### {item['name']}", "", item["text"] or f"（失败：{item['error']}）"])
    parts.append("")
    return "\n".join(parts)
