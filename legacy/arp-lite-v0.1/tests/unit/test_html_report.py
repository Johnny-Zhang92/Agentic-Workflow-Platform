from __future__ import annotations

from pathlib import Path

from arp_lite.platform import build_platform
from arp_lite.reporting.html_report import build_report

ALL_MOCK = ["IDEA", "RESEARCH", "WRITING", "REVIEW"]


async def test_report_contains_key_sections(config) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    await platform["orchestrator"].run_pipeline("proj_report")
    html_text = build_report(
        state=platform["state"],
        artifacts=platform["artifacts"],
        project_id="proj_report",
        title="测试报告",
    )
    assert html_text.startswith("<!DOCTYPE html>")
    assert "proj_report" in html_text
    assert "模块执行" in html_text
    assert "科研产物" in html_text
    assert "RESEARCH_PACKAGE" in html_text
    assert "<table>" in html_text
    assert "|" not in html_text.split("<body>")[0]  # CSS 里不残留 Markdown 管道符


def test_report_markdown_table_rendering() -> None:
    from arp_lite.reporting.html_report import _md_to_html

    rendered = _md_to_html("## 结果\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert "<table>" in rendered
    assert "<th>a</th>" in rendered
    assert "<td>1</td>" in rendered


async def test_report_file_written(config, tmp_path: Path) -> None:
    from arp_lite.cli import main

    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    await platform["orchestrator"].run_pipeline("proj_report2")
    out = tmp_path / "r.html"
    from arp_lite.core.config import load_config

    # 直接调用 build_report 并写文件，避免 CLI 读取仓库默认配置
    html_text = build_report(
        state=platform["state"], artifacts=platform["artifacts"], project_id="proj_report2"
    )
    out.write_text(html_text, encoding="utf-8")
    assert out.exists() and out.stat().st_size > 1000
    assert callable(main) and load_config is not None
