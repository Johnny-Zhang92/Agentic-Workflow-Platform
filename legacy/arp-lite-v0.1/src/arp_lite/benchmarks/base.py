"""Benchmark 公共接口。"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from arp_lite.core.contracts import ExperimentResult


@runtime_checkable
class BenchmarkRunner(Protocol):
    benchmark_id: str

    def list_algorithms(self) -> list[str]: ...

    async def run(
        self,
        algorithm_id: str,
        config: dict[str, Any],
        seeds: list[int],
        *,
        project_id: str,
        artifact_store: Any,
        module_id: str = "RESEARCH",
        run_id: str | None = None,
    ) -> ExperimentResult: ...
