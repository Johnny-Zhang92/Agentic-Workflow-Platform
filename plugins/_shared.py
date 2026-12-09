"""插件公共工具：多 Agent 并发执行与结果构造。"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from core.contracts import Finding, PluginResult, PluginStatus


def run_agents(tasks: dict[str, Callable[[], Any]]) -> dict[str, Any]:
    """按名字并发执行多个 Agent 函数（用线程模拟 MAF 的并行 Executor）。"""
    results: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=max(1, len(tasks))) as pool:
        futures = {name: pool.submit(fn) for name, fn in tasks.items()}
        for name, future in futures.items():
            try:
                results[name] = future.result()
            except Exception as exc:  # noqa: BLE001
                results[name] = {"error": f"{type(exc).__name__}: {exc}"}
    return results


def parse_json(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[start : end + 1]) if start >= 0 and end > start else {}
    return data if isinstance(data, dict) else {}


def completed(
    request,
    plugin_id: str,
    *,
    summary: str,
    artifacts: list,
    findings: list[Finding] | None = None,
    metrics: dict | None = None,
    revision_tasks: list | None = None,
    status: PluginStatus = PluginStatus.COMPLETED,
    next_action: str | None = None,
    error_code: str | None = None,
    error_message: str | None = None,
) -> PluginResult:
    return PluginResult(
        request_id=request.request_id,
        project_id=request.project_id,
        run_id=request.run_id,
        action_id=request.action_id,
        plugin_id=plugin_id,
        status=status,
        summary=summary,
        artifacts=artifacts,
        findings=findings or [],
        revision_tasks=revision_tasks or [],
        metrics=metrics or {},
        next_action=next_action,
        error_code=error_code,
        error_message=error_message,
    )


def text_of(ctx, artifact_ids: list[str], limit: int = 4000) -> str:
    chunks: list[str] = []
    for artifact_id in artifact_ids:
        try:
            chunks.append(f"### {artifact_id}\n{ctx.read_text(artifact_id)[:limit]}")
        except Exception:  # noqa: BLE001
            continue
    return "\n\n".join(chunks) if chunks else "（无输入材料）"
