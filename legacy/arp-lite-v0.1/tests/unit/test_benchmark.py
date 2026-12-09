from __future__ import annotations

from arp_lite.platform import build_platform

ALL_MOCK = ["IDEA", "RESEARCH", "WRITING", "REVIEW"]
BENCH = "q_learning_maximization_bias"


async def test_benchmark_produces_artifacts_and_metrics(config) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    platform["state"].create_project("bench_p1")
    result = await platform["benchmarks"].run(
        BENCH,
        "double_q_learning",
        {"num_steps": 300, "num_actions": 4},
        [0, 1],
        project_id="bench_p1",
        artifact_store=platform["artifacts"],
    )
    assert result.status == "completed"
    assert len(result.output_artifacts) == 4
    assert result.metrics["aggregate"]["seed_count"] == 2
    assert "overestimation_bias_mean" in result.metrics["aggregate"]
    types = {a.artifact_type for a in result.output_artifacts}
    assert {"EXPERIMENT_CONFIG", "RAW_DATA", "RESULT_TABLE", "EXPERIMENT_LOG"} <= types


async def test_benchmark_is_deterministic_per_seed(config) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    platform["state"].create_project("bench_p2")
    kwargs = dict(
        config={"num_steps": 200, "num_actions": 4},
        seeds=[7],
        project_id="bench_p2",
        artifact_store=platform["artifacts"],
    )
    first = await platform["benchmarks"].run(BENCH, "q_learning", **kwargs)
    second = await platform["benchmarks"].run(BENCH, "q_learning", **kwargs)
    assert first.metrics["per_seed"][0]["q_rmse"] == second.metrics["per_seed"][0]["q_rmse"]


async def test_double_q_reduces_bias_on_average(config) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    platform["state"].create_project("bench_p3")
    kwargs = dict(
        config={"num_steps": 4000, "num_actions": 8, "reward_noise_std": 1.0},
        seeds=[0, 1, 2, 3, 4],
        project_id="bench_p3",
        artifact_store=platform["artifacts"],
    )
    ql = await platform["benchmarks"].run(BENCH, "q_learning", **kwargs)
    dql = await platform["benchmarks"].run(BENCH, "double_q_learning", **kwargs)
    assert dql.metrics["aggregate"]["q_rmse_mean"] < ql.metrics["aggregate"]["q_rmse_mean"]
