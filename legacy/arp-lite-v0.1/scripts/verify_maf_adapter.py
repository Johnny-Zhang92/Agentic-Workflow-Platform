"""验证 maf_adapter 的真实 MAF 后端（需先安装 agent-framework）。"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, "src")

from arp_lite.runtime import maf_adapter  # noqa: E402


async def main() -> int:
    print("HAS_MAF:", maf_adapter.HAS_MAF, "version:", maf_adapter.MAF_VERSION)
    print("backend(auto):", maf_adapter.backend_name())
    os.environ["ARP_USE_MAF"] = "1"

    steps = [
        maf_adapter.Step("normalize", lambda text: text.strip().upper()),
        maf_adapter.Step("wrap", lambda text: f"<{text}>"),
    ]
    workflow = maf_adapter.build_linear_workflow(steps, backend="maf")
    result = await maf_adapter.run_workflow(workflow, "  arp lite  ")
    print("RESULT:", repr(result))
    if result != "<ARP LITE>":
        print("FAIL: 结果不符合预期")
        return 1
    print("ADAPTER_MAF_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
