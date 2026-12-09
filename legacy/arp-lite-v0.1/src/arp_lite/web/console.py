"""ARP-Lite 只读 Web 控制台（V0.2 预览）。

设计约束：
- 零额外依赖（标准库 http.server + 服务端渲染 HTML），不引入 FastAPI/React；
- 默认只监听 127.0.0.1，通过 `ssh -L` 隧道访问，不对外暴露；
- 只读：不触发 pipeline、不改状态，避免与 CLI/Worker 的单写者假设冲突；
- 数据直接读 data/state 的 JSON/JSONL 和 data/artifacts 的 metadata，不另建库。

访问：
    arp-lite serve --port 8000
    ssh -L 8000:127.0.0.1:8000 grf
    浏览器打开 http://127.0.0.1:8000
"""

from __future__ import annotations

import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from arp_lite.reporting.html_report import CSS, _csv_preview, _esc, _md_to_html, _status_badge
from arp_lite.storage.artifact_store import ArtifactStore
from arp_lite.storage.state_store import StateStore

PAGE_CSS = (
    CSS
    + """
.nav { background: #111827; padding: 10px 32px; }
.nav a { color: #e5e7eb; text-decoration: none; margin-right: 18px; font-size: 14px; }
.nav a:hover { color: #fff; text-decoration: underline; }
a { color: #1d4ed8; }
.grid2 { display: grid; grid-template-columns: 180px 1fr; gap: 10px 16px; font-size: 13px; }
.grid2 .k { color: #6b7280; }
.pill { display: inline-block; padding: 1px 8px; border-radius: 4px; background: #eef2ff;
        color: #3730a3; font-size: 12px; margin-right: 6px; }
.mono { font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
.empty { color: #9ca3af; padding: 20px; text-align: center; }
.statusline { display: flex; gap: 12px; align-items: center; }
"""
)


def _page(title: str, body: str, *, script: str = "") -> bytes:
    html_text = (
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{_esc(title)} · ARP-Lite Console</title><style>{PAGE_CSS}</style></head><body>"
        "<div class='nav'>"
        "<a href='/'>项目</a><a href='/api/projects'>JSON API</a>"
        "<span style='color:#6b7280;font-size:13px'>ARP-Lite V0.1 · 只读控制台</span>"
        "</div>"
        f"<main>{body}</main>{script}</body></html>"
    )
    return html_text.encode("utf-8")


class ConsoleApp:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.state = StateStore(config["paths"]["state_dir"])
        self.artifacts = ArtifactStore(config["paths"]["artifact_dir"])

    # ------------------------------------------------------------ 数据
    def list_projects(self) -> list[dict[str, Any]]:
        root = self.state.root / "projects"
        if not root.exists():
            return []
        projects = []
        for path in sorted(root.glob("*/project.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                project = json.loads(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            pid = project.get("project_id") or path.parent.name
            projects.append(
                {
                    "project_id": pid,
                    "status": project.get("status"),
                    "updated_at": project.get("updated_at"),
                    "modules": project.get("completed_modules", []),
                    "revision_round": project.get("revision_round", 0),
                    "runs": len(list((path.parent / "runs").glob("*.json"))),
                    "tasks": len(list((path.parent / "tasks").glob("*.json"))),
                }
            )
        return projects

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        try:
            return self.state.load_project(project_id)
        except Exception:  # noqa: BLE001
            return None

    def events(self, project_id: str, limit: int = 60) -> list[dict[str, Any]]:
        path = self.state.project_dir(project_id) / "events.jsonl"
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return rows[-limit:]

    def artifact_meta(self, artifact_id: str) -> dict[str, Any] | None:
        if not self.artifacts.exists(artifact_id):
            self.artifacts.rebuild_index()
        try:
            meta = self.artifacts._load_meta(  # noqa: SLF001 - 同一包的内部读法
                self.artifacts._index.get(artifact_id, ""), artifact_id
            )
        except Exception:  # noqa: BLE001
            return None
        return meta

    # ------------------------------------------------------------ 页面
    def page_index(self) -> bytes:
        projects = self.list_projects()
        if not projects:
            body = "<section><h2>项目</h2><p class='empty'>还没有项目。先运行 <code>arp-lite pipeline</code> 或 <code>arp-lite run</code>。</p></section>"
            return _page("项目", body)
        rows = []
        for item in projects:
            rows.append(
                "<tr>"
                f"<td><a href='/project/{_esc(item['project_id'])}'>{_esc(item['project_id'])}</a></td>"
                f"<td>{_status_badge(str(item['status']))}</td>"
                f"<td>{item['runs']}</td><td>{item['tasks']}</td>"
                f"<td>{_esc(item['revision_round'])}</td>"
                f"<td>{_esc(', '.join(item['modules']) or '-')}</td>"
                f"<td class='small'>{_esc(item['updated_at'])}</td>"
                "</tr>"
            )
        body = (
            "<section><h2>项目</h2><table><thead><tr>"
            "<th>项目</th><th>状态</th><th>执行</th><th>修改任务</th><th>轮次</th>"
            "<th>已完成模块</th><th>更新时间</th></tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></section>"
        )
        return _page("项目", body)

    def page_project(self, project_id: str) -> bytes | None:
        project = self.get_project(project_id)
        if project is None:
            return None
        runs = self.state.list_runs(project_id)
        tasks = self.state.list_tasks(project_id)
        metas = self.artifacts.list_by_project(project_id)
        events = self.events(project_id, limit=40)
        approvals = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((self.state.project_dir(project_id) / "approvals").glob("*.json"))
        ]

        cards = [
            ("状态", _status_badge(str(project["status"]))),
            ("执行次数", str(len(runs))),
            ("产物", str(len(metas))),
            ("修改任务", str(len(tasks))),
            ("修改轮次", str(project.get("revision_round", 0))),
        ]
        card_html = "".join(
            f"<div class='card'><div class='k'>{_esc(k)}</div><div class='v'>{v}</div></div>"
            for k, v in cards
        )

        run_rows = "".join(
            "<tr>"
            f"<td>{_esc(r.get('module_id'))}</td>"
            f"<td>{_status_badge(str(r.get('status')))}</td>"
            f"<td class='mono'>{_esc(r.get('run_id'))}</td>"
            f"<td>{_esc(r.get('revision_round'))}</td>"
            f"<td>{_esc(r.get('duration_ms') or '-')}</td>"
            f"<td>{_esc(r.get('error_message') or '')}</td>"
            "</tr>"
            for r in runs
        )

        task_section = ""
        if tasks:
            task_rows = "".join(
                "<tr>"
                f"<td class='mono'>{_esc(t.get('task_id'))}</td>"
                f"<td>{_esc(t.get('target_module'))}</td>"
                f"<td>{_esc(t.get('issue_category'))}</td>"
                f"<td>{_status_badge(str(t.get('status')))}</td>"
                f"<td>{_esc(t.get('required_action'))}</td>"
                "</tr>"
                for t in tasks
            )
            task_section = (
                "<section><h2>修改任务</h2><table><thead><tr>"
                "<th>任务</th><th>目标模块</th><th>类别</th><th>状态</th><th>要求</th>"
                f"</tr></thead><tbody>{task_rows}</tbody></table></section>"
            )

        timeline = [
            e
            for e in events
            if e.get("event_type")
            in {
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
        ]
        timeline_html = "".join(
            "<li>"
            f"<div class='t'>{_esc(e.get('timestamp'))} · {_esc(e.get('module_id') or '-')}</div>"
            f"<div>{_esc(e.get('event_type'))} "
            f"<span class='small'>{_esc(json.dumps(e.get('payload') or {}, ensure_ascii=False)[:160])}</span></div>"
            "</li>"
            for e in timeline[-30:]
        )

        artifact_items = []
        by_type: dict[str, list[dict[str, Any]]] = {}
        for meta in metas:
            by_type.setdefault(meta["artifact_type"], []).append(meta)
        for artifact_type in sorted(by_type):
            artifact_items.append(f"<h3>{_esc(artifact_type)}</h3><ul>")
            for meta in by_type[artifact_type]:
                latest = max(meta["versions"], key=lambda v: v["version"])
                artifact_items.append(
                    "<li><a href='/project/"
                    f"{_esc(project_id)}/artifact/{_esc(meta['artifact_id'])}'>"
                    f"{_esc(meta['artifact_id'])}</a> "
                    f"<span class='small'>v{latest['version']} · "
                    f"{_esc(meta.get('filename'))} · {latest.get('size_bytes')} B</span></li>"
                )
            artifact_items.append("</ul>")

        approval_html = (
            "".join(
                f"<tr><td>{_esc(a.get('stage'))}</td><td>{_esc(a.get('decision'))}</td>"
                f"<td>{_esc(a.get('note'))}</td><td class='small'>{_esc(a.get('decided_at'))}</td></tr>"
                for a in approvals
            )
            or "<tr><td colspan='4' class='small'>无</td></tr>"
        )

        body = f"""
<header><h1>项目：{_esc(project_id)}</h1>
<div class='meta'>状态：<span id='status'>{_esc(project['status'])}</span> ·
更新：{_esc(project.get('updated_at'))} · 已完成模块：{_esc(', '.join(project.get('completed_modules', [])) or '-')}</div>
</header>
<section><h2>概览</h2><div class='grid'>{card_html}</div></section>
<section><h2>模块执行</h2>
<table><thead><tr><th>模块</th><th>状态</th><th>Run</th><th>轮次</th><th>耗时(ms)</th><th>错误</th></tr></thead>
<tbody>{run_rows or "<tr><td colspan='6' class='small'>无执行记录</td></tr>"}</tbody></table></section>
{task_section}
<section><h2>关键事件</h2><ul class='timeline'>{timeline_html or "<li class='small'>无</li>"}</ul></section>
<section><h2>科研产物（{len(metas)}）</h2>{''.join(artifact_items) or "<p class='small'>无</p>"}</section>
<section><h2>人工审批</h2>
<table><thead><tr><th>阶段</th><th>决定</th><th>备注</th><th>时间</th></tr></thead>
<tbody>{approval_html}</tbody></table></section>
"""
        script = f"""
<script>
const pid = {json.dumps(project_id)};
async function tick() {{
  try {{
    const resp = await fetch('/api/project/' + encodeURIComponent(pid));
    if (!resp.ok) return;
    const data = await resp.json();
    const el = document.getElementById('status');
    if (el) el.textContent = data.status;
  }} catch (e) {{}}
}}
setInterval(tick, 3000);
</script>
"""
        return _page(project_id, body, script=script)

    def page_artifact(self, project_id: str, artifact_id: str) -> bytes | None:
        meta = self.artifact_meta(artifact_id)
        if meta is None:
            return None
        latest = max(meta["versions"], key=lambda v: v["version"])
        try:
            text = self.artifacts.get_path_sync(artifact_id, version=latest["version"]).read_text(
                encoding="utf-8"
            )
        except Exception:  # noqa: BLE001
            return _page(
                artifact_id,
                f"<section><h2>{_esc(artifact_id)}</h2><p class='empty'>文件不可读</p></section>",
            )
        if latest.get("media_type") == "text/csv" or latest["filename"].endswith(".csv"):
            rendered = _csv_preview(text, max_rows=40)
        elif latest["filename"].endswith(".md"):
            rendered = _md_to_html(text)
        else:
            rendered = f"<pre>{_esc(text[:20000])}</pre>"
        versions = "".join(
            f"<tr><td>v{v['version']}</td><td class='mono'>{_esc(v['sha256'][:16])}…</td>"
            f"<td>{v.get('size_bytes')} B</td><td class='small'>{_esc(v.get('created_at'))}</td></tr>"
            for v in meta["versions"]
        )
        body = f"""
<header><h1>{_esc(meta['artifact_type'])}</h1>
<div class='meta'><span class='mono'>{_esc(artifact_id)}</span> ·
{_esc(meta.get('filename'))} · 项目 <a href='/project/{_esc(project_id)}'>{_esc(project_id)}</a></div></header>
<section><h2>版本</h2><table><thead><tr><th>版本</th><th>sha256</th><th>大小</th><th>时间</th></tr></thead>
<tbody>{versions}</tbody></table></section>
<section><h2>内容预览</h2>{rendered}</section>
"""
        return _page(artifact_id, body)

    # ------------------------------------------------------------ API
    def api_projects(self) -> bytes:
        return json.dumps(self.list_projects(), ensure_ascii=False).encode("utf-8")

    def api_project(self, project_id: str) -> bytes | None:
        project = self.get_project(project_id)
        if project is None:
            return None
        return json.dumps(
            {
                "project_id": project_id,
                "status": project.get("status"),
                "revision_round": project.get("revision_round", 0),
                "completed_modules": project.get("completed_modules", []),
                "updated_at": project.get("updated_at"),
            },
            ensure_ascii=False,
        ).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    app: ConsoleApp
    server_version = "ARP-Lite-Console/0.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send(self, body: bytes, *, status: int = 200, content_type: str = "text/html; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _not_found(self) -> None:
        body = _page("404", "<section><h2>404</h2><p>页面或项目不存在。</p></section>")
        self._send(body, status=404)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        parts = [urllib.parse.unquote(p) for p in path.split("/") if p]

        try:
            if path == "/" or path == "":
                return self._send(self.app.page_index())
            if path == "/healthz":
                return self._send(b'{"ok":true}', content_type="application/json")
            if path == "/api/projects":
                return self._send(self.app.api_projects(), content_type="application/json")
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "project":
                body = self.app.api_project(parts[2])
                if body is None:
                    return self._send(b'{"error":"not found"}', status=404, content_type="application/json")
                return self._send(body, content_type="application/json")
            if len(parts) == 2 and parts[0] == "project":
                body = self.app.page_project(parts[1])
                return self._send(body) if body else self._not_found()
            if len(parts) == 4 and parts[0] == "project" and parts[2] == "artifact":
                body = self.app.page_artifact(parts[1], parts[3])
                return self._send(body) if body else self._not_found()
            return self._not_found()
        except BrokenPipeError:
            return
        except Exception as exc:  # noqa: BLE001
            body = _page(
                "500",
                f"<section><h2>500</h2><pre>{_esc(type(exc).__name__ + ': ' + str(exc))}</pre></section>",
            )
            self._send(body, status=500)


def serve(config: dict[str, Any], host: str = "127.0.0.1", port: int = 8000) -> None:
    app = ConsoleApp(config)
    handler = type("BoundHandler", (Handler,), {"app": app})
    server = ThreadingHTTPServer((host, port), handler)
    actual = server.server_address[1]
    print(f"ARP-Lite 控制台已启动：http://{host}:{actual}")
    if host == "127.0.0.1":
        print(f"远程访问：ssh -L {actual}:127.0.0.1:{actual} grf  然后打开 http://127.0.0.1:{actual}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()
