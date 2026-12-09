"""四个模块共用的 Agent 调用工具。

设计约束：
- 模型调用统一走 context.models（平台 Model Gateway），不自行创建客户端；
- 所有结构化输出必须能被 json.loads 解析，失败时带错误信息重试一次；
- 提示词里明确禁止编造引用、DOI 与实验数据。
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Iterable, Sequence

ANTI_FABRICATION = """
硬性约束（违反即视为不合格输出）：
1. 不得编造论文标题、作者、DOI、URL 或期刊名；没有来源就写“未提供来源”。
2. 不得编造实验数值；所有数字必须来自输入材料。
3. 不确定时明确写 null 或 confidence，不要猜。
4. 只输出要求的 JSON 结构，不要附加解释文字。
""".strip()


class AgentOutputError(RuntimeError):
    """Agent 返回无法解析或缺少必需字段。"""


def truncate(text: str, limit: int = 4000) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "\n...[截断]"


def extract_json(raw: str) -> dict[str, Any]:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw).strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.S)
        candidate = match.group(0) if match else raw
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            # 推理模型可能把 JSON 截断；尝试截到最后一个右括号
            cut = candidate.rfind("}")
            if cut <= 0:
                raise AgentOutputError(f"输出不是 JSON：{raw[:200]}") from None
            data = json.loads(candidate[: cut + 1])
    if not isinstance(data, dict):
        raise AgentOutputError(f"JSON 顶层必须是对象：{raw[:200]}")
    return data


async def agent_json(
    context: Any,
    *,
    agent_id: str,
    system: str,
    user: str,
    profile: str = "default",
    required: Sequence[str] = (),
    retries: int = 2,
) -> dict[str, Any]:
    """调用模型并返回 JSON；失败时把错误回填给模型修正。"""
    await context.events.emit(
        "AGENT_STARTED", {"agent_id": agent_id, "profile": profile}, agent_id=agent_id
    )
    base = f"{system}\n\n{ANTI_FABRICATION}\n\n{user}"
    prompt = base
    last_error = ""
    for attempt in range(retries + 1):
        if attempt:
            prompt = (
                f"{base}\n\n"
                f"上一次输出不可解析或被截断：{last_error}。\n"
                "请重新输出，要求：只输出一个完整闭合的 JSON 对象；不要代码块标记；"
                "条目数量减半；每个字符串不超过 80 字。"
            )
        raw = await asyncio.to_thread(
            context.models.complete, prompt, profile_name=profile, json_mode=True
        )
        try:
            data = extract_json(raw)
            missing = [key for key in required if key not in data]
            if missing:
                raise AgentOutputError(f"缺少字段 {missing}")
            await context.events.emit(
                "AGENT_COMPLETED",
                {"agent_id": agent_id, "keys": sorted(data)[:8]},
                agent_id=agent_id,
            )
            return data
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)[:200]
    raise AgentOutputError(f"{agent_id} 连续 {retries + 1} 次输出不合法：{last_error}")


async def agent_text(
    context: Any,
    *,
    agent_id: str,
    system: str,
    user: str,
    profile: str = "writer",
) -> str:
    await context.events.emit("AGENT_STARTED", {"agent_id": agent_id}, agent_id=agent_id)
    prompt = f"{system}\n\n{ANTI_FABRICATION}\n\n{user}"
    text = await asyncio.to_thread(
        context.models.complete, prompt, profile_name=profile, json_mode=False
    )
    await context.events.emit(
        "AGENT_COMPLETED", {"agent_id": agent_id, "chars": len(text)}, agent_id=agent_id
    )
    return text


async def read_inputs(
    context: Any, refs: Iterable[Any], *, limit: int = 4000
) -> list[dict[str, str]]:
    """把输入 Artifact 读成 {type, id, text}，供提示词使用。"""
    out: list[dict[str, str]] = []
    for ref in refs:
        try:
            text = await context.artifacts.get_text(ref.artifact_id)
        except Exception:  # noqa: BLE001 - 单个文件读不到不应中断
            text = ""
        out.append(
            {
                "artifact_id": ref.artifact_id,
                "artifact_type": ref.artifact_type,
                "filename": ref.filename,
                "text": truncate(text, limit),
            }
        )
    return out


def format_inputs(items: list[dict[str, str]], total_limit: int = 9000) -> str:
    chunks: list[str] = []
    used = 0
    for item in items:
        block = (
            f"### {item['artifact_type']} ({item['artifact_id']})\n{item['text']}\n"
        )
        if used + len(block) > total_limit:
            block = block[: max(0, total_limit - used)]
        chunks.append(block)
        used += len(block)
        if used >= total_limit:
            break
    return "\n".join(chunks) if chunks else "（无输入材料）"
