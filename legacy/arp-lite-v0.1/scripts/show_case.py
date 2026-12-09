"""打印某个 case 的最后一轮审稿意见摘要与关键指标。"""

from __future__ import annotations

import json
import pathlib
import sys

project = sys.argv[1] if len(sys.argv) > 1 else "case4"
art = pathlib.Path("data_local/artifacts") / project

decisions = sorted(art.glob("*/v*/review_decision.json"), key=lambda p: p.stat().st_mtime)
if not decisions:
    raise SystemExit("no review_decision found")
last = decisions[-1]
data = json.loads(last.read_text(encoding="utf-8"))
print("decision:", data["decision"], "mean_score:", data.get("mean_score"), "round:", data.get("revision_round"))
for issue in data.get("issues", []):
    print(f"- [{issue['severity']}] {issue['category']} -> {issue['target_module']}: {issue['description'][:160]}")

packages = sorted(art.glob("*/v*/research_package.md"), key=lambda p: p.stat().st_mtime)
if packages:
    text = packages[-1].read_text(encoding="utf-8")
    print("\n=== research package head ===")
    print("\n".join(text.splitlines()[:60]))
