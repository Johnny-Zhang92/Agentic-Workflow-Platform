"""导出 case3 的 artifact 清单与关键文件，供教学案例包使用。"""

from __future__ import annotations

import json
import pathlib
import shutil
import sys

PROJECT = sys.argv[1] if len(sys.argv) > 1 else "case4"
ROOT = pathlib.Path("data_local")
ART = ROOT / "artifacts" / PROJECT
OUT = pathlib.Path("case_studies") / (sys.argv[2] if len(sys.argv) > 2 else "qlearning_noise_bias")
(OUT / "artifacts").mkdir(parents=True, exist_ok=True)

meta = [json.loads(p.read_text(encoding="utf-8")) for p in ART.glob("*/metadata.json")]
rows = []
for m in meta:
    v = m["versions"][-1]
    rows.append(
        {
            "artifact_id": m["artifact_id"],
            "type": m["artifact_type"],
            "filename": v["filename"],
            "version": v["version"],
            "created_at": v["created_at"],
            "size_bytes": v["size_bytes"],
            "sha256": v["sha256"],
            "path": str(ART / m["artifact_id"] / f"v{v['version']}" / v["filename"]),
        }
    )
rows.sort(key=lambda r: r["created_at"])

keep_types = {
    "IDEA_DOSSIER",
    "IDEA_ASSESSMENT",
    "METHOD",
    "EXPERIMENT_CONFIG",
    "RESEARCH_PACKAGE",
    "MANUSCRIPT",
    "CLAIM_LEDGER",
    "REFERENCES",
    "REVISION_REPORT",
    "REVIEW_REPORT",
    "REVIEW_DECISION",
    "SOURCE_CODE",
}
for row in rows:
    if row["type"] in keep_types:
        target = OUT / "artifacts" / f"{row['type']}_{row['artifact_id']}_{row['filename']}"
        shutil.copyfile(row["path"], target)

(OUT / "artifacts_index.json").write_text(
    json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("copied", sum(1 for r in rows if r["type"] in keep_types), "of", len(rows))
for row in rows:
    print(f"{row['created_at'][11:19]} {row['type']:18} {row['artifact_id']} {row['filename']}")
