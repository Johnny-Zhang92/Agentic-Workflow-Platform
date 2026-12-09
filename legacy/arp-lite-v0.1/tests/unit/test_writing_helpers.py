from __future__ import annotations

from modules.writing.module import WritingModule

MATERIAL = """
## 真实结果（不同噪声档）
| 噪声 | 候选 bias | 基线 bias | bias 差 | 候选 RMSE | 基线 RMSE |
|---|---:|---:|---:|---:|---:|
| 0.5 | 0.000738 | -0.088310 | 0.089048 | 0.097888 | 0.123334 |
| 2.0 | 0.002848 | -0.251997 | 0.254845 | 0.425972 | 0.631706 |

## 分析
- 结论：支持
"""


def test_tables_are_appended_when_manuscript_has_none() -> None:
    draft = "# 论文\n\n结果见表 1，偏差明显降低。"
    out = WritingModule._ensure_result_tables(draft, MATERIAL)
    assert "## 结果表" in out
    assert "| 0.5 | 0.000738" in out
    assert "bias 差 = 候选" in out


def test_existing_table_is_not_duplicated() -> None:
    draft = "# 论文\n\n| 指标 | 值 |\n|---|---:|\n| bias | 0.1 |\n"
    out = WritingModule._ensure_result_tables(draft, MATERIAL)
    assert out == draft


def test_missing_material_is_noop() -> None:
    draft = "# 论文\n\n没有表格。"
    assert WritingModule._ensure_result_tables(draft, "无结果") == draft
