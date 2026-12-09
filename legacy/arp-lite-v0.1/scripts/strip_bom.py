"""去掉被 PowerShell 写入的 UTF-8 BOM。"""

from __future__ import annotations

import pathlib

fixed = []
for path in pathlib.Path(".").rglob("*.py"):
    if any(part in {".venv", "data", "data_local", "__pycache__"} for part in path.parts):
        continue
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        path.write_bytes(raw[3:])
        fixed.append(str(path))
print("fixed:", len(fixed))
for item in fixed:
    print(" -", item)
