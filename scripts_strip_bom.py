"""去掉 UTF-8 BOM（PowerShell 写入文件时可能带上）。"""

from __future__ import annotations

import pathlib

fixed = 0
for path in pathlib.Path(".").rglob("*.py"):
    if any(part in {".venv", "data", "__pycache__", "node_modules"} for part in path.parts):
        continue
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        path.write_bytes(raw[3:])
        fixed += 1
print("fixed", fixed)
