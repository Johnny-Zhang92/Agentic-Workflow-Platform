"""ARP-Lite 命令行入口。

用法示例：
    python -m arp_lite.cli doctor
    python -m arp_lite.cli run --module IDEA --mock
    python -m arp_lite.cli pipeline --project-id demo1 --mock-modules WRITING,REVIEW
    python -m arp_lite.cli benchmark run --algorithm double_q_learning --steps 3000
    python -m arp_lite.cli evaluate pipeline
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from arp_lite.core.config import load_config, repo_root
from arp_lite.core.contracts import MODULE_IDS, ModuleRequest, ModuleStatus, new_id
from arp_lite.core.exceptions import ArpError
from arp_lite.platform import build_platform


# --------------------------------------------------------------- 基础设施
def _load_dotenv(root: Path) -> None:
    env_file = root / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _prepare_config(args: argparse.Namespace) -> dict[str, Any]:
    root = repo_root()
    _load_dotenv(root)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return load_config(getattr(args, "config", None))


def _print(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def _parse_kv(items: Sequence[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items or []:
        if "=" not in item:
            raise ArpError(f"--param 需要 k=v 形式，收到 {item!r}")
        key, value = item.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def _parse_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


# ---------------------------------------------------------------- 子命令
async def _cmd_run(args: argparse.Namespace, config: dict[str, Any]) -> int:
    use_mock = ["IDEA", "RESEARCH", "WRITING", "REVIEW"] if args.mock else []
    platform = build_platform(config, use_mock=use_mock, approval_mode="auto")
    module_id = args.module.upper()
    if module_id not in MODULE_IDS:
        raise ArpError(f"--module 必须是 {MODULE_IDS} 之一")

    payload: dict[str, Any] = {}
    if args.input:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    project_id = args.project_id or payload.get("project_id") or f"standalone_{module_id.lower()}"
    state = platform["state"]
    if not state.project_exists(project_id):
        state.create_project(project_id, name=project_id)
        platform["events"].emit("PROJECT_CREATED", project_id=project_id)

    request = ModuleRequest(
        project_id=project_id,
        module_id=module_id,
        task_description=args.task or payload.get("task_description", f"{module_id} standalone run"),
        input_artifacts=payload.get("input_artifacts", []),
        parameters={**payload.get("parameters", {}), **_parse_kv(args.param)},
        revision_round=int(payload.get("revision_round", 0)),
    )
    result = await platform["runner"].run(request)
    _print(
        {
            "project_id": project_id,
            "run_id": result.run_id,
            "module_id": result.module_id,
            "status": result.status.value,
            "artifacts": [a.model_dump() for a in result.output_artifacts],
            "findings": [f.model_dump() for f in result.findings],
            "summary": result.summary,
            "error": result.error_message,
        }
    )
    return 0 if result.status is ModuleStatus.COMPLETED else 1


async def _cmd_pipeline(args: argparse.Namespace, config: dict[str, Any]) -> int:
    mock_ids = _parse_list(args.mock_modules)
    platform = build_platform(config, use_mock=mock_ids, approval_mode=args.approval_mode)
    modules = _parse_list(args.modules) or None
    templates: dict[str, str] = {}
    if getattr(args, "idea", None):
        templates["IDEA"] = (
            f"研究想法：{args.idea}\n研究背景：{getattr(args, 'background', None) or '未提供'}"
        )
    report = await platform["orchestrator"].run_pipeline(
        args.project_id, modules=modules, resume=not args.no_resume, templates=templates
    )
    _print(report.to_dict())
    if report.status == "completed":
        return 0
    return 1 if report.status in {"failed", "human_decision"} else 0


async def _cmd_resolve(args: argparse.Namespace, config: dict[str, Any]) -> int:
    """人工裁决：项目停在 HUMAN_DECISION 时，由人决定结束方式。"""
    from arp_lite.orchestration.state_machine import StateMachine

    platform = build_platform(config)
    state = platform["state"]
    events = platform["events"]
    machine = StateMachine(state, events)
    project = state.load_project(args.project_id)
    if project["status"] != "HUMAN_DECISION":
        _print(
            {
                "ok": False,
                "error": f"项目当前状态为 {project['status']}，只有 HUMAN_DECISION 需要人工裁决",
            }
        )
        return 2

    if args.decision == "accept":
        machine.transition_project(
            project, "COMPLETED", reason=f"human decision: {args.note or 'accepted'}"
        )
        events.emit(
            "PROJECT_COMPLETED",
            project_id=args.project_id,
            payload={"human_decision": "accept", "note": args.note},
        )
    else:
        machine.transition_project(
            project, "CANCELLED", reason=f"human decision: {args.note or 'rejected'}"
        )
        events.emit(
            "PROJECT_FAILED",
            project_id=args.project_id,
            payload={"human_decision": "reject", "note": args.note},
        )
    _print(
        {
            "project_id": args.project_id,
            "decision": args.decision,
            "status": state.load_project(args.project_id)["status"],
            "note": args.note,
        }
    )
    return 0


def _cmd_serve(args: argparse.Namespace, config: dict[str, Any]) -> int:
    from arp_lite.web.console import serve

    serve(config, host=args.host, port=args.port)
    return 0


def _cmd_report(args: argparse.Namespace, config: dict[str, Any]) -> int:
    from arp_lite.reporting.html_report import build_report

    platform = build_platform(config)
    html_text = build_report(
        state=platform["state"],
        artifacts=platform["artifacts"],
        project_id=args.project_id,
        title=args.title,
    )
    out = Path(args.out or (Path(config["paths"]["data_dir"]) / "reports" / f"{args.project_id}.html"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text, encoding="utf-8")
    _print({"ok": True, "path": str(out.resolve()), "bytes": len(html_text)})
    return 0


async def _cmd_rebuild_index(args: argparse.Namespace, config: dict[str, Any]) -> int:
    platform = build_platform(config)
    count = platform["artifacts"].rebuild_index()
    _print({"ok": True, "artifacts_indexed": count})
    return 0


async def _cmd_approve(args: argparse.Namespace, config: dict[str, Any]) -> int:
    platform = build_platform(config)
    decision = "approve" if args.command == "approve" else "reject"
    record = platform["approvals"].decide(args.project_id, args.stage.upper(), decision, note=args.note or "")
    _print(record)
    return 0


def _cmd_status(args: argparse.Namespace, config: dict[str, Any]) -> int:
    platform = build_platform(config)
    state = platform["state"]
    project = state.load_project(args.project_id)
    runs = state.list_runs(args.project_id)
    tasks = state.list_tasks(args.project_id)
    payload = {
        "project": project,
        "runs": [
            {k: r.get(k) for k in ("run_id", "module_id", "status", "duration_ms", "attempts", "revision_round")}
            for r in runs
        ],
        "tasks": [{k: t.get(k) for k in ("task_id", "target_module", "status", "issue_category")} for t in tasks],
        "approvals": [
            json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((state.project_dir(args.project_id) / "approvals").glob("*.json"))
        ],
    }
    _print(payload)
    return 0


def _cmd_events(args: argparse.Namespace, config: dict[str, Any]) -> int:
    platform = build_platform(config)
    events = platform["events"].read_events(args.project_id)
    _print(events[-args.limit :] if args.limit else events)
    return 0


def _cmd_artifacts(args: argparse.Namespace, config: dict[str, Any]) -> int:
    platform = build_platform(config)
    artifacts = platform["artifacts"].list_by_project(args.project_id)
    _print(
        [
            {
                "artifact_id": m["artifact_id"],
                "type": m["artifact_type"],
                "filename": m["filename"],
                "versions": [v["version"] for v in m["versions"]],
                "sha256": [v["sha256"][:12] for v in m["versions"]],
            }
            for m in artifacts
        ]
    )
    return 0


async def _cmd_benchmark_run(args: argparse.Namespace, config: dict[str, Any]) -> int:
    platform = build_platform(config)
    project_id = args.project_id or f"bench_{args.algorithm}"
    state = platform["state"]
    if not state.project_exists(project_id):
        state.create_project(project_id, name=project_id)
    cfg = {
        "num_actions": args.actions,
        "reward_noise_std": args.noise,
        "num_steps": args.steps,
        "alpha": args.alpha,
        "epsilon": args.epsilon,
    }
    seeds = [int(s) for s in args.seeds.split(",")] if args.seeds else [0, 1, 2, 3, 4]
    result = await platform["benchmarks"].run(
        args.benchmark,
        args.algorithm,
        cfg,
        seeds,
        project_id=project_id,
        artifact_store=platform["artifacts"],
    )
    _print(result.model_dump())
    return 0


def _cmd_benchmark_list(args: argparse.Namespace, config: dict[str, Any]) -> int:
    platform = build_platform(config)
    registry = platform["benchmarks"]
    _print(
        {
            "benchmarks": registry.list_benchmarks(),
            "algorithms": {
                name: registry.list_algorithms(name) for name in registry.list_benchmarks()
            },
        }
    )
    return 0


async def _cmd_evaluate(args: argparse.Namespace, config: dict[str, Any]) -> int:
    from arp_lite.evaluation.module_evaluator import evaluate_module
    from arp_lite.evaluation.pipeline_evaluator import evaluate_pipeline

    if args.target == "pipeline":
        result = await evaluate_pipeline(config, project_id=args.project_id)
    else:
        platform = build_platform(config)
        result = await evaluate_module(args.module.upper(), platform=platform)
    _print(result)
    return 0 if result.get("ok") else 1


async def _cmd_doctor(args: argparse.Namespace, config: dict[str, Any]) -> int:
    from arp_lite.runtime import maf_adapter

    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    add("python>=3.11", sys.version_info >= (3, 11), sys.version.split()[0])
    try:
        import pydantic

        add("pydantic>=2", pydantic.VERSION.startswith("2"), pydantic.VERSION)
    except Exception as exc:  # noqa: BLE001
        add("pydantic>=2", False, str(exc))
    try:
        import yaml

        add("pyyaml", True, yaml.__version__)
    except Exception as exc:  # noqa: BLE001
        add("pyyaml", False, str(exc))

    for key in ("state_dir", "artifact_dir", "log_dir"):
        path = Path(config["paths"][key])
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            add(f"可写 {key}", True, str(path))
        except Exception as exc:  # noqa: BLE001
            add(f"可写 {key}", False, f"{path}: {exc}")

    use_maf = maf_adapter.backend_name() == "agent_framework"
    add(
        "MAF 已安装",
        maf_adapter.HAS_MAF or not use_maf,
        (
            str(maf_adapter.MAF_VERSION)
            if maf_adapter.HAS_MAF
            else "未安装（可选；当前走进程内执行器，设 ARP_USE_MAF=1 则必须具备）"
        ),
    )
    add("MAF 后端", True, maf_adapter.backend_name())

    platform = build_platform(config, use_mock=["IDEA", "RESEARCH", "WRITING", "REVIEW"])
    registry = platform["registry"]
    add("模块注册", len(registry) == 4, ",".join(registry.ids()))
    add("路由规则", len(platform["router"]._rules) > 0, f"{len(platform['router']._rules)} 类问题")
    add("benchmark", bool(platform["benchmarks"].list_benchmarks()), ",".join(platform["benchmarks"].list_benchmarks()))

    profile = args.model_profile
    provider = config.get("models", {}).get(profile, {}).get("provider", "mock")
    if args.with_model or provider != "mock":
        try:
            answer = platform["models"].complete("只回复两个字：可用", profile_name=profile)
            add(f"模型 {profile}", True, answer[:120])
        except Exception as exc:  # noqa: BLE001
            add(f"模型 {profile}", False, str(exc))
    else:
        add(f"模型 {profile}", True, "provider=mock（未请求真实模型）")

    ok = all(item["ok"] for item in checks)
    _print({"ok": ok, "checks": checks})
    return 0 if ok else 1


# ------------------------------------------------------------------ 解析
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="arp-lite", description="ARP-Lite V0.1 CLI")
    parser.add_argument("--config", default=None, help="配置文件路径（默认 configs/default.yaml）")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="独立运行一个模块")
    run.add_argument("--module", required=True, choices=[m.lower() for m in MODULE_IDS] + list(MODULE_IDS))
    run.add_argument("--input", default=None)
    run.add_argument("--task", default=None)
    run.add_argument("--project-id", default=None)
    run.add_argument("--param", action="append", default=[])
    run.add_argument("--mock", action="store_true", help="用 Mock 模块替代学生实现")

    pipeline = sub.add_parser("pipeline", help="按阶段调度四个模块")
    pipeline.add_argument("--project-id", required=True)
    pipeline.add_argument("--modules", default=None)
    pipeline.add_argument("--mock-modules", default=None, help="逗号分隔，例如 WRITING,REVIEW")
    pipeline.add_argument("--approval-mode", choices=["auto", "manual"], default=None)
    pipeline.add_argument("--no-resume", action="store_true")
    pipeline.add_argument("--idea", default=None, help="研究想法，传给 IDEA 模块")
    pipeline.add_argument("--background", default=None, help="研究背景")

    for name in ("approve", "reject"):
        appr = sub.add_parser(name, help=f"人工{name}")
        appr.add_argument("--project-id", required=True)
        appr.add_argument("--stage", required=True)
        appr.add_argument("--note", default="")

    status = sub.add_parser("status", help="查看项目状态")
    status.add_argument("--project-id", required=True)

    sub.add_parser("rebuild-index", help="重建 Artifact 索引（手工拷贝 data 后使用）")

    serve_cmd = sub.add_parser("serve", help="启动只读 Web 控制台（默认 127.0.0.1）")
    serve_cmd.add_argument("--host", default="127.0.0.1")
    serve_cmd.add_argument("--port", type=int, default=8000)

    report = sub.add_parser("report", help="生成单文件 HTML 可视化报告")
    report.add_argument("--project-id", required=True)
    report.add_argument("--out", default=None)
    report.add_argument("--title", default=None)

    resolve = sub.add_parser("resolve", help="对 HUMAN_DECISION 项目做人工裁决")
    resolve.add_argument("--project-id", required=True)
    resolve.add_argument("--decision", choices=["accept", "reject"], required=True)
    resolve.add_argument("--note", default="")

    events = sub.add_parser("events", help="查看事件流")
    events.add_argument("--project-id", required=True)
    events.add_argument("--limit", type=int, default=20)

    artifacts = sub.add_parser("artifacts", help="列出项目 Artifact")
    artifacts.add_argument("--project-id", required=True)

    bench = sub.add_parser("benchmark", help="Benchmark 操作")
    bench_sub = bench.add_subparsers(dest="bench_command", required=True)
    bench_list = bench_sub.add_parser("list")
    bench_run = bench_sub.add_parser("run")
    bench_run.add_argument("--benchmark", default="q_learning_maximization_bias")
    bench_run.add_argument("--algorithm", default="double_q_learning")
    bench_run.add_argument("--seeds", default=None)
    bench_run.add_argument("--steps", type=int, default=3000)
    bench_run.add_argument("--actions", type=int, default=8)
    bench_run.add_argument("--noise", type=float, default=1.0)
    bench_run.add_argument("--alpha", type=float, default=0.1)
    bench_run.add_argument("--epsilon", type=float, default=0.1)
    bench_run.add_argument("--project-id", default=None)

    evaluate = sub.add_parser("evaluate", help="契约与流程验收")
    evaluate.add_argument("target", choices=["contract", "pipeline"])
    evaluate.add_argument("--module", default="IDEA")
    evaluate.add_argument("--project-id", default="eval_pipeline")

    doctor = sub.add_parser("doctor", help="环境与依赖自检")
    doctor.add_argument("--with-model", action="store_true")
    doctor.add_argument("--model-profile", default="default")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = _prepare_config(args)
        if args.command == "run":
            return asyncio.run(_cmd_run(args, config))
        if args.command == "pipeline":
            return asyncio.run(_cmd_pipeline(args, config))
        if args.command in ("approve", "reject"):
            return asyncio.run(_cmd_approve(args, config))
        if args.command == "status":
            return _cmd_status(args, config)
        if args.command == "serve":
            return _cmd_serve(args, config)
        if args.command == "report":
            return _cmd_report(args, config)
        if args.command == "rebuild-index":
            return asyncio.run(_cmd_rebuild_index(args, config))
        if args.command == "resolve":
            return asyncio.run(_cmd_resolve(args, config))
        if args.command == "events":
            return _cmd_events(args, config)
        if args.command == "artifacts":
            return _cmd_artifacts(args, config)
        if args.command == "benchmark":
            if args.bench_command == "list":
                return _cmd_benchmark_list(args, config)
            return asyncio.run(_cmd_benchmark_run(args, config))
        if args.command == "evaluate":
            return asyncio.run(_cmd_evaluate(args, config))
        if args.command == "doctor":
            return asyncio.run(_cmd_doctor(args, config))
    except ArpError as exc:
        _print({"ok": False, "error": exc.to_dict()})
        return 2
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
