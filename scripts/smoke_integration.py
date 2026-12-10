#!/usr/bin/env python3
"""ARP-Lite 联调冒烟脚本（只依赖标准库）。

用途：在真实模型 / Docker Runner 环境下，用一条命令验证平台主链路是否还能跑通。

用法：
    python scripts/smoke_integration.py --base-url http://127.0.0.1:8000
    python scripts/smoke_integration.py --base-url http://127.0.0.1:8000 --expect-real-model
    python scripts/smoke_integration.py --runner-url http://127.0.0.1:8100 --require-runner

配合 scripts/dev_local.ps1（SQLite + Mock 模型）可先验证链路本身，再切真实模型。
退出码：0 = 全部通过；1 = 有步骤失败（会打印失败点）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

RESULTS: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, "PASS" if ok else "FAIL", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return ok


def request(
    base: str,
    method: str,
    path: str,
    payload: dict | None = None,
    raw: bytes | None = None,
    content_type: str | None = None,
    timeout: float = 60.0,
) -> tuple[int, Any]:
    url = base.rstrip("/") + path
    data = raw
    headers: dict[str, str] = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            if "application/json" in (resp.headers.get("Content-Type") or ""):
                return resp.status, json.loads(body.decode("utf-8"))
            return resp.status, body.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def multipart(field: str, filename: str, content: bytes, mime: str) -> tuple[bytes, str]:
    boundary = "----arp" + uuid.uuid4().hex
    parts = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'.encode(),
        f"Content-Type: {mime}\r\n\r\n".encode(),
        content,
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def wait_status(base: str, run_id: str, targets: set[str], timeout: float) -> str:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        code, body = request(base, "GET", f"/api/v1/runs/{run_id}")
        if code != 200:
            raise RuntimeError(f"查询运行失败：{code} {body}")
        last = body.get("status", "")
        if last in targets:
            return last
        time.sleep(1.0)
    raise TimeoutError(f"等待状态 {targets} 超时，最后状态 {last}")


def approve(base: str, run_id: str, stage: str, note: str) -> None:
    code, body = request(
        base,
        "POST",
        f"/api/v1/runs/{run_id}/approvals",
        {"stage": stage, "decision": "approve", "note": note},
    )
    if code != 200:
        raise RuntimeError(f"审批失败：{code} {body}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ARP-Lite 联调冒烟")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=300.0, help="整个流程的等待上限（秒）")
    parser.add_argument("--expect-real-model", action="store_true", help="要求 llm_mode=real")
    parser.add_argument("--runner-url", default="", help="可选：Experiment Runner 地址")
    parser.add_argument("--require-runner", action="store_true")
    parser.add_argument("--keep", action="store_true", help="结束后不取消运行")
    args = parser.parse_args(argv)
    base = args.base_url.rstrip("/")
    started = time.time()

    # 1. 健康检查
    code, health = request(base, "GET", "/healthz")
    if not record("健康检查", code == 200 and health.get("ok") is True, str(health)):
        return 1
    llm_mode = health.get("llm_mode")
    record(
        "模型模式",
        (llm_mode == "real") if args.expect_real_model else True,
        f"llm_mode={llm_mode}",
    )

    # 2. 插件注册
    code, plugins = request(base, "GET", "/api/v1/plugins")
    ids = {item["plugin_id"] for item in (plugins.get("plugins") or [])}
    record(
        "插件注册",
        code == 200 and ids == {"arp.idea", "arp.research", "arp.writing", "arp.review"},
        f"{sorted(ids)} invalid={plugins.get('invalid')}",
    )

    # 3. Runner 可用性（可选）
    if args.runner_url:
        rc, rb = request(args.runner_url.rstrip("/"), "GET", "/v1/healthz", timeout=10)
        ok = rc == 200
        record("Runner 健康检查", ok or not args.require_runner, f"{rc} {rb}")
        if args.require_runner and not ok:
            return 1
    else:
        record("Runner 健康检查", True, "未提供 --runner-url，SKIP")

    # 4. 创建项目 + 上传材料
    code, project = request(
        base,
        "POST",
        "/api/v1/projects",
        {
            "name": f"smoke-{int(time.time())}",
            "idea": "在动作价值估计存在随机误差时，最大值运算会产生多大正偏差？",
            "background": "两阶段 MDP，K=10，sigma=1.0",
        },
    )
    if not record("创建项目", code == 200 and "project_id" in project, str(project)[:200]):
        return 1
    project_id = project["project_id"]

    body, ctype = multipart(
        "file", "notes.md", b"# smoke notes\n\ncorpus only.\n", "text/markdown"
    )
    code, upload = request(
        base, "POST", f"/api/v1/projects/{project_id}/uploads", raw=body, content_type=ctype
    )
    record(
        "上传材料",
        code == 200 and len(str(upload.get("sha256", ""))) == 64,
        f"upload_id={upload.get('upload_id')}",
    )

    # 5. 启动运行
    code, run = request(base, "POST", f"/api/v1/projects/{project_id}/runs")
    if not record("启动科研流程", code == 200 and "run_id" in run, str(run)[:200]):
        return 1
    run_id = run["run_id"]

    # 6. 依次过门禁
    try:
        status = wait_status(base, run_id, {"WAITING_IDEA_APPROVAL"}, args.timeout)
        record("IDEA 门禁", status == "WAITING_IDEA_APPROVAL", status)
        approve(base, run_id, "IDEA", "smoke")

        status = wait_status(base, run_id, {"WAITING_RESEARCH_APPROVAL"}, args.timeout)
        record("RESEARCH 门禁", status == "WAITING_RESEARCH_APPROVAL", status)
        approve(base, run_id, "RESEARCH", "smoke")

        status = wait_status(
            base,
            run_id,
            {"FINAL_APPROVAL", "HUMAN_REVIEW_REQUIRED", "COMPLETED"},
            args.timeout,
        )
        record("进入终审", status in {"FINAL_APPROVAL", "HUMAN_REVIEW_REQUIRED", "COMPLETED"}, status)
        if status == "FINAL_APPROVAL":
            approve(base, run_id, "FINAL", "smoke")
            status = wait_status(base, run_id, {"COMPLETED"}, args.timeout)
            record("完成", status == "COMPLETED", status)
    except (TimeoutError, RuntimeError) as exc:
        record("运行推进", False, str(exc))
        return 1

    # 7. 产物与导出
    code, artifacts = request(base, "GET", f"/api/v1/projects/{project_id}/artifacts")
    types = {item["artifact_type"] for item in artifacts}
    record(
        "产物类型",
        {"idea_audit_report", "manuscript", "review_decision"} <= types,
        f"{len(artifacts)} 个 / {len(types)} 类",
    )
    code, export = request(base, "GET", f"/api/v1/projects/{project_id}/export?format=md")
    record("导出 Markdown", code == 200 and len(str(export)) > 100, f"{len(str(export))} 字符")

    # 8. 插件 action 与 schema
    code, actions = request(base, "GET", "/api/v1/plugins/arp.idea/actions")
    kinds = {item.get("action_kind") for item in actions.get("actions", [])}
    record("插件 action 枚举", code == 200 and "start_stage" in kinds, str(sorted(k for k in kinds if k)))
    code, schema = request(base, "GET", "/api/v1/plugins/arp.idea/schemas/IdeaSubmission")
    record("Schema 导出", code == 200 and "idea" in (schema.get("schema", {}).get("properties") or {}), "")

    # 9. 事件
    code, events = request(base, "GET", f"/api/v1/runs/{run_id}/events")
    seen = {item["event_type"] for item in events}
    record(
        "事件",
        {"stage.started", "stage.completed", "approval.required"} <= seen,
        f"{len(events)} 条 / {len(seen)} 类",
    )

    if not args.keep:
        request(base, "POST", f"/api/v1/runs/{run_id}/cancel")

    failed = [item for item in RESULTS if item[1] == "FAIL"]
    elapsed = round(time.time() - started, 1)
    print(f"\n结果：{len(RESULTS)} 项，FAIL {len(failed)}，耗时 {elapsed}s", flush=True)
    if failed:
        for name, _, detail in failed:
            print(f"  - {name}: {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
