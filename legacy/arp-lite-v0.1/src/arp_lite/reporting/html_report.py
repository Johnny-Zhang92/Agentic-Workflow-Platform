"""把一次科研项目渲染成单文件 HTML 报告（无外部依赖、可直接双击打开）。

用途：给不熟悉命令行的同学/老师看运行状态、事件时间线、评审意见和科研产物。
"""

from __future__ import annotations

import csv
import html
import io
import json
from pathlib import Path
from typing import Any

from arp_lite.storage.artifact_store import ArtifactStore
from arp_lite.storage.state_store import StateStore

CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
       background: #f6f7f9; color: #1f2328; line-height: 1.6; }
header { background: #1f2937; color: #fff; padding: 24px 32px; }
header h1 { margin: 0 0 6px; font-size: 22px; }
header .meta { color: #c9d1d9; font-size: 13px; }
main { max-width: 1180px; margin: 0 auto; padding: 24px 20px 60px; }
section { background: #fff; border: 1px solid #e3e6ea; border-radius: 8px;
          padding: 18px 22px; margin-bottom: 18px; }
h2 { font-size: 17px; margin: 0 0 12px; padding-bottom: 8px; border-bottom: 1px solid #eef0f2; }
h3 { font-size: 15px; margin: 16px 0 8px; }
.badge { display: inline-block; padding: 2px 10px; border-radius: 999px;
         font-size: 12px; font-weight: 600; }
.badge.ok { background: #d1fae5; color: #065f46; }
.badge.warn { background: #fef3c7; color: #92400e; }
.badge.bad { background: #fee2e2; color: #991b1b; }
.badge.run { background: #dbeafe; color: #1e40af; }
table { width: 100%; border-collapse: collapse; font-size: 13px; margin: 8px 0 4px; }
th, td { border: 1px solid #e5e7eb; padding: 6px 9px; text-align: left; vertical-align: top; }
th { background: #f3f4f6; font-weight: 600; }
tr:nth-child(even) td { background: #fafbfc; }
code, pre { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }
pre { background: #0d1117; color: #e6edf3; padding: 14px; border-radius: 6px;
      overflow: auto; font-size: 12.5px; line-height: 1.5; }
details { margin: 6px 0; }
summary { cursor: pointer; color: #1d4ed8; font-size: 13px; }
.small { color: #6b7280; font-size: 12px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
.card { background: #fafbfc; border: 1px solid #e5e7eb; border-radius: 6px; padding: 12px 14px; }
.card .k { font-size: 12px; color: #6b7280; }
.card .v { font-size: 20px; font-weight: 600; margin-top: 2px; }
.timeline { list-style: none; padding: 0; margin: 0; }
.timeline li { border-left: 3px solid #93c5fd; padding: 4px 0 10px 14px; margin-left: 4px; font-size: 13px; }
.timeline .t { color: #6b7280; font-family: ui-monospace, monospace; font-size: 12px; }
"""


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _md_to_html(text: str) -> str:
    """极简 Markdown 渲染：标题、列表、代码块、管道表格、段落。"""
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            i += 1
            block: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            out.append(f"<pre>{_esc(chr(10).join(block))}</pre>")
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").replace(":", "").replace("-", "").strip()) == set():
            header = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            table = ["<table><thead><tr>"]
            table += [f"<th>{_esc(c)}</th>" for c in header]
            table.append("</tr></thead><tbody>")
            for row in rows:
                table.append("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in row) + "</tr>")
            table.append("</tbody></table>")
            out.append("".join(table))
            continue
        if stripped.startswith("#"):
            level = min(4, len(stripped) - len(stripped.lstrip("#")))
            out.append(f"<h{level + 2}>{_esc(stripped.lstrip('# ').strip())}</h{level + 2}>")
            i += 1
            continue
        if stripped.startswith(("- ", "* ")):
            items: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(("- ", "* ")):
                items.append(f"<li>{_esc(lines[i].strip()[2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if stripped:
            paragraph: list[str] = []
            while i < len(lines) and lines[i].strip() and not lines[i].strip().startswith(("#", "|", "- ", "* ", "```")):
                paragraph.append(lines[i].strip())
                i += 1
            out.append(f"<p>{_esc(' '.join(paragraph))}</p>")
            continue
        i += 1
    return "\n".join(out)


def _csv_preview(text: str, max_rows: int = 12) -> str:
    reader = csv.reader(io.StringIO(text))
    rows = []
    for index, row in enumerate(reader):
        if index > max_rows:
            break
        rows.append(row)
    if not rows:
        return "<p class='small'>（空文件）</p>"
    head, *body = rows
    table = ["<table><thead><tr>"] + [f"<th>{_esc(c)}</th>" for c in head] + ["</tr></thead><tbody>"]
    for row in body:
        table.append("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in row) + "</tr>")
    table.append("</tbody></table>")
    return "".join(table)


def _artifact_preview(path: Path, media: str, max_chars: int = 4000) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return "<p class='small'>（二进制文件，未预览）</p>"
    if media == "text/csv" or path.suffix.lower() == ".csv":
        return _csv_preview(text)
    if path.suffix.lower() in {".md", ".markdown"}:
        return _md_to_html(text[:max_chars])
    if path.suffix.lower() in {".json", ".yaml", ".yml"}:
        return f"<pre>{_esc(text[:max_chars])}</pre>"
    return f"<pre>{_esc(text[:max_chars])}</pre>"


def _status_badge(status: str) -> str:
    mapping = {
        "COMPLETED": "ok",
        "RUNNING": "run",
        "HUMAN_DECISION": "warn",
        "FAILED": "bad",
        "CANCELLED": "bad",
        "NEEDS_REVISION": "warn",
        "REVISION_PENDING": "warn",
    }
    return f"<span class='badge {mapping.get(status, 'run')}'>{_esc(status)}</span>"


def build_report(
    *,
    state: StateStore,
    artifacts: ArtifactStore,
    project_id: str,
    title: str | None = None,
) -> str:
    project = state.load_project(project_id)
    runs = state.list_runs(project_id)
    tasks = state.list_tasks(project_id)
    events = []
    event_file = state.project_dir(project_id) / "events.jsonl"
    if event_file.exists():
        for line in event_file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))
    approvals = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((state.project_dir(project_id) / "approvals").glob("*.json"))
    ]
    metas = artifacts.list_by_project(project_id)

    parts: list[str] = []
    parts.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>")
    parts.append(f"<title>{_esc(title or project_id)} · ARP-Lite</title>")
    parts.append(f"<style>{CSS}</style></head><body>")
    parts.append("<header>")
    parts.append(f"<h1>{_esc(title or project.get('name') or project_id)}</h1>")
    parts.append(
        f"<div class='meta'>项目 {_esc(project_id)} · 状态 {_esc(project['status'])} · "
        f"修改轮次 {_esc(project.get('revision_round', 0))} · 生成于 ARP-Lite V0.1</div>"
    )
    parts.append("</header><main>")

    # 概览
    parts.append("<section><h2>概览</h2><div class='grid'>")
    cards = [
        ("项目状态", project["status"]),
        ("模块执行次数", len(runs)),
        ("产出文件", len(metas)),
        ("修改任务", len(tasks)),
        ("事件条数", len(events)),
        ("人工审批", len(approvals)),
    ]
    for key, value in cards:
        parts.append(f"<div class='card'><div class='k'>{_esc(key)}</div><div class='v'>{_esc(value)}</div></div>")
    parts.append("</div></section>")

    # 阶段执行
    parts.append("<section><h2>模块执行</h2><table><thead><tr>")
    parts.append("<th>模块</th><th>状态</th><th>Run ID</th><th>修改轮</th><th>耗时(ms)</th><th>事件数</th>")
    parts.append("</tr></thead><tbody>")
    for run in runs:
        run_events = sum(1 for e in events if e.get("run_id") == run.get("run_id"))
        parts.append(
            "<tr>"
            f"<td>{_esc(run.get('module_id'))}</td>"
            f"<td>{_status_badge(str(run.get('status')))}</td>"
            f"<td><code>{_esc(run.get('run_id'))}</code></td>"
            f"<td>{_esc(run.get('revision_round'))}</td>"
            f"<td>{_esc(run.get('duration_ms') or '-')}</td>"
            f"<td>{run_events}</td>"
            "</tr>"
        )
    parts.append("</tbody></table></section>")

    # 修改任务
    if tasks:
        parts.append("<section><h2>修改任务（Revision）</h2><table><thead><tr>")
        parts.append("<th>任务</th><th>目标模块</th><th>类别</th><th>状态</th><th>要求</th>")
        parts.append("</tr></thead><tbody>")
        for task in tasks:
            parts.append(
                "<tr>"
                f"<td><code>{_esc(task.get('task_id'))}</code></td>"
                f"<td>{_esc(task.get('target_module'))}</td>"
                f"<td>{_esc(task.get('issue_category'))}</td>"
                f"<td>{_status_badge(str(task.get('status')))}</td>"
                f"<td>{_esc(task.get('required_action'))}</td>"
                "</tr>"
            )
        parts.append("</tbody></table></section>")

    # 事件时间线（只显示关键事件）
    interesting = {
        "PROJECT_CREATED",
        "MODULE_STARTED",
        "MODULE_COMPLETED",
        "MODULE_FAILED",
        "REVISION_CREATED",
        "REVISION_ROUTED",
        "REVISION_COMPLETED",
        "APPROVAL_GRANTED",
        "APPROVAL_REQUIRED",
        "PROJECT_COMPLETED",
        "PROJECT_FAILED",
    }
    timeline = [e for e in events if e.get("event_type") in interesting]
    if timeline:
        parts.append("<section><h2>关键事件</h2><ul class='timeline'>")
        for event in timeline[-60:]:
            parts.append(
                "<li>"
                f"<div class='t'>{_esc(event.get('timestamp'))} · {_esc(event.get('module_id') or '-')}</div>"
                f"<div>{_esc(event.get('event_type'))} "
                f"<span class='small'>{_esc(json.dumps(event.get('payload') or {}, ensure_ascii=False)[:200])}</span></div>"
                "</li>"
            )
        parts.append("</ul></section>")

    # 产物
    if metas:
        parts.append("<section><h2>科研产物</h2>")
        by_type: dict[str, list[dict[str, Any]]] = {}
        for meta in metas:
            by_type.setdefault(meta["artifact_type"], []).append(meta)
        for artifact_type in sorted(by_type):
            parts.append(f"<h3>{_esc(artifact_type)}（{len(by_type[artifact_type])}）</h3>")
            for meta in by_type[artifact_type]:
                latest = max(meta["versions"], key=lambda v: v["version"])
                path = artifacts.root / latest["relative_path"]
                parts.append("<details>")
                parts.append(
                    f"<summary><code>{_esc(meta['artifact_id'])}</code> · "
                    f"v{_esc(latest['version'])} · {_esc(meta.get('filename'))} · "
                    f"{_esc(latest.get('size_bytes'))} B</summary>"
                )
                parts.append(_artifact_preview(path, latest.get("media_type", "text/plain")))
                parts.append("</details>")
        parts.append("</section>")

    parts.append("<section><h2>人工审批</h2>")
    if approvals:
        parts.append("<table><thead><tr><th>阶段</th><th>决定</th><th>备注</th><th>时间</th></tr></thead><tbody>")
        for item in approvals:
            parts.append(
                "<tr>"
                f"<td>{_esc(item.get('stage'))}</td>"
                f"<td>{_esc(item.get('decision'))}</td>"
                f"<td>{_esc(item.get('note'))}</td>"
                f"<td>{_esc(item.get('decided_at'))}</td>"
                "</tr>"
            )
        parts.append("</tbody></table>")
    else:
        parts.append("<p class='small'>无（自动模式或尚未审批）</p>")
    parts.append("</section>")

    parts.append("</main></body></html>")
    return "\n".join(parts)
