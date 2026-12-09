from __future__ import annotations

import pytest

from arp_lite.core.contracts import MODULE_IDS
from arp_lite.evaluation.module_evaluator import evaluate_module
from arp_lite.platform import build_platform

ALL_MOCK = ["IDEA", "RESEARCH", "WRITING", "REVIEW"]


@pytest.mark.parametrize("module_id", MODULE_IDS)
async def test_mock_module_passes_contract(config, module_id: str) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    result = await evaluate_module(module_id, platform=platform)
    failed = [check for check in result["checks"] if not check["ok"]]
    assert result["ok"], f"{module_id} 契约检查失败：{failed}"


async def test_unregistered_module_is_reported(config) -> None:
    platform = build_platform(config, use_mock=["IDEA", "RESEARCH", "WRITING"], approval_mode="auto")
    platform["registry"]._modules.pop("REVIEW")
    result = await evaluate_module("REVIEW", platform=platform)
    assert result["ok"] is False
    assert any("C001" in check["name"] for check in result["checks"])
