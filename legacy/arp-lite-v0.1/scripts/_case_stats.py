"""抽取 case4 最新一轮的关键数字，用于案例说明。"""

from __future__ import annotations

import json
import pathlib

art = pathlib.Path("data_local/artifacts/case4")
pkgs = sorted(art.glob("*/v*/research_package.md"), key=lambda p: p.stat().st_mtime)
text = pkgs[-1].read_text(encoding="utf-8")
lines = text.splitlines()
start = lines.index("## 真实结果（不同噪声档）")
print("\n".join(lines[start : start + 8]))

dec = sorted(art.glob("*/v*/review_decision.json"), key=lambda p: p.stat().st_mtime)[-1]
data = json.loads(dec.read_text(encoding="utf-8"))
print("\nmean_score:", round(data["mean_score"], 3), "issues:", len(data["issues"]))
from collections import Counter

print("severity:", Counter(i["severity"] for i in data["issues"]))
print("target:", Counter(i["target_module"] for i in data["issues"]))
