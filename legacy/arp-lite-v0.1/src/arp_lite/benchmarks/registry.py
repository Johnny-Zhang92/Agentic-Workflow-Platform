"""Benchmark 注册表：Agent 只能调用已注册的 benchmark_id / algorithm_id。"""

from __future__ import annotations

from typing import Any

from arp_lite.benchmarks.base import BenchmarkRunner
from arp_lite.core.contracts import ExperimentResult
from arp_lite.core.exceptions import ConfigError


class BenchmarkRegistry:
    def __init__(self) -> None:
        self._runners: dict[str, BenchmarkRunner] = {}

    def register(self, runner: BenchmarkRunner) -> None:
        if runner.benchmark_id in self._runners:
            raise ConfigError(f"benchmark 重复注册：{runner.benchmark_id}")
        self._runners[runner.benchmark_id] = runner

    def list_benchmarks(self) -> list[str]:
        return sorted(self._runners)

    def list_algorithms(self, benchmark_id: str) -> list[str]:
        return self.get(benchmark_id).list_algorithms()

    def get(self, benchmark_id: str) -> BenchmarkRunner:
        runner = self._runners.get(benchmark_id)
        if runner is None:
            raise ConfigError(
                f"benchmark 未注册：{benchmark_id}；可用 {self.list_benchmarks()}"
            )
        return runner

    async def run(
        self,
        benchmark_id: str,
        algorithm_id: str,
        config: dict[str, Any],
        seeds: list[int],
        *,
        project_id: str,
        artifact_store: Any,
        module_id: str = "RESEARCH",
        run_id: str | None = None,
    ) -> ExperimentResult:
        runner = self.get(benchmark_id)
        if algorithm_id not in runner.list_algorithms():
            raise ConfigError(
                f"算法未注册：{algorithm_id}；可用 {runner.list_algorithms()}"
            )
        return await runner.run(
            algorithm_id,
            config,
            seeds,
            project_id=project_id,
            artifact_store=artifact_store,
            module_id=module_id,
            run_id=run_id,
        )


def build_default_registry() -> BenchmarkRegistry:
    from arp_lite.benchmarks.q_learning.runner import QLearningBenchmarkRunner

    registry = BenchmarkRegistry()
    registry.register(QLearningBenchmarkRunner())
    return registry
