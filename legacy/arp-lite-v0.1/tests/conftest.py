from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def config(tmp_path: Path) -> dict[str, Any]:
    data = tmp_path / "data"
    return {
        "repo_root": str(REPO_ROOT),
        "runtime": {
            "default_timeout_seconds": 5,
            "max_module_retries": 1,
            "approval_mode": "auto",
        },
        "paths": {
            "data_dir": str(data),
            "state_dir": str(data / "state"),
            "artifact_dir": str(data / "artifacts"),
            "log_dir": str(data / "logs"),
        },
        "modules": {"order": ["IDEA", "RESEARCH", "WRITING", "REVIEW"], "mock": []},
        "revision": {
            "max_rounds": 2,
            "max_task_attempts": 2,
            "rules_file": str(REPO_ROOT / "configs" / "revision_rules.yaml"),
        },
        "models": {"default": {"provider": "mock", "model": "mock-default"}},
        "benchmark": {"default_benchmark": "q_learning_maximization_bias"},
    }


@pytest.fixture()
def platform(config: dict[str, Any]):
    from arp_lite.platform import build_platform

    return build_platform(
        config,
        use_mock=["IDEA", "RESEARCH", "WRITING", "REVIEW"],
        approval_mode="auto",
    )
