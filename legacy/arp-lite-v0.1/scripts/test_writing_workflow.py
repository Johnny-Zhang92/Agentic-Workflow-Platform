"""单独验证 WRITING 模块的工作流后端（进程内 / 真实 MAF）。

在服务器上：
    uv run python scripts/test_writing_workflow.py            # 默认后端
    ARP_USE_MAF=1 uv run python scripts/test_writing_workflow.py
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys

sys.path.insert(0, "src")
sys.path.insert(0, os.getcwd())

from arp_lite.core.config import load_config  # noqa: E402
from arp_lite.core.contracts import ArtifactRef, ModuleRequest  # noqa: E402
from arp_lite.platform import build_platform  # noqa: E402


async def main() -> int:
    env_file = pathlib.Path(".env")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())
    config = load_config()
    platform = build_platform(config)
    state = platform["state"]
    project = state.load_project("case4")
    research = project.get("stage_artifacts", {}).get("RESEARCH") or []
    if not research:
        print("case4 没有 RESEARCH artifacts")
        return 1
    refs = [ArtifactRef(**item) for item in research[:4]]

    request = ModuleRequest(
        project_id="case4",
        module_id="WRITING",
        task_description="workflow backend check",
        input_artifacts=refs,
        parameters={},
        revision_round=2,
        timeout_seconds=900,
    )
    from modules.writing.module import WritingModule

    from arp_lite.runtime.module_runner import build_runner

    class _Single:
        def get(self, module_id: str):
            assert module_id == "WRITING"
            return WritingModule()

        def __contains__(self, item: object) -> bool:
            return True

    runner = build_runner(
        registry=_Single(),  # type: ignore[arg-type]
        state=state,
        events=platform["events"],
        artifacts=platform["artifacts"],
        models=platform["models"],
        tools=platform["tools"],
        config=config,
    )
    result = await runner.run(request)
    print(
        json.dumps(
            {
                "status": result.status.value,
                "summary": result.summary,
                "backend": result.metrics.get("workflow_backend"),
                "artifacts": [a.artifact_type for a in result.output_artifacts],
                "error": result.error_message,
            },
            ensure_ascii=False,
        )
    )
    return 0 if result.status.value == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
