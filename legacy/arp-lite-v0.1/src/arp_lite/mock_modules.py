"""四个 Mock 模块：只用于平台联调和集成测试，不代表科研质量。

Mock 模块遵守与真实模块完全相同的契约，因此可以验证：
模块注册、Artifact 传递、状态迁移、Review 决定解析、Revision 路由与重新执行。
"""

from __future__ import annotations

from typing import Any, ClassVar

from arp_lite.core.context import ModuleContext
from arp_lite.core.contracts import (
    Finding,
    ModuleManifest,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
    ReviewDecision,
    RevisionTask,
)


class MockModule:
    MODULE_ID: ClassVar[str]
    NAME: ClassVar[str]
    ARTIFACT_TYPE: ClassVar[str]
    FILENAME: ClassVar[str]
    CAPABILITIES: ClassVar[list[str]]

    @property
    def manifest(self) -> ModuleManifest:
        return ModuleManifest(
            module_id=self.MODULE_ID,
            name=self.NAME,
            version="0.1.0-mock",
            description=f"{self.NAME}（Mock，仅用于平台联调）",
            capabilities=self.CAPABILITIES,
        )

    def render(self, request: ModuleRequest) -> str:
        raise NotImplementedError

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult:
        await context.events.emit(
            "AGENT_STARTED",
            {"agent_id": "mock_worker", "revision_round": request.revision_round},
            agent_id="mock_worker",
        )
        body = self.render(request)
        ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type=self.ARTIFACT_TYPE,
            filename=self.FILENAME,
            content=body,
            created_by_module=self.MODULE_ID,
            created_by_run=request.run_id,
        )
        await context.events.emit(
            "AGENT_COMPLETED",
            {"agent_id": "mock_worker", "artifact_id": ref.artifact_id},
            agent_id="mock_worker",
        )
        return ModuleResult(
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=self.MODULE_ID,
            status=ModuleStatus.COMPLETED,
            output_artifacts=[ref],
            findings=[
                Finding(
                    category="mock_output",
                    severity="info",
                    description="这是 Mock 模块输出，不能作为科研结论使用",
                    evidence_artifact_ids=[ref.artifact_id],
                    confidence=0.0,
                )
            ],
            metrics={"mock": True, "revision_round": request.revision_round},
            summary=f"{self.NAME} 已完成（Mock）",
        )


class MockIdeaModule(MockModule):
    MODULE_ID = "IDEA"
    NAME = "Idea Intelligence"
    ARTIFACT_TYPE = "IDEA_DOSSIER"
    FILENAME = "idea_dossier.md"
    CAPABILITIES = ["literature_analysis", "novelty_assessment", "idea_optimization"]

    def render(self, request: ModuleRequest) -> str:
        return f"""# Idea Dossier（Mock）

任务：{request.task_description}

## 1. 研究问题
- 待核查的 Idea：{request.parameters.get("idea", "未提供")}

## 2. 文献线索
- [Mock] 未执行真实检索。真实模块必须给出可追溯的论文来源。

## 3. 创新性判断
- 状态：待验证
- 置信度：0.0（Mock 不提供判断）

## 4. 优化建议
- 明确 baseline 与评价指标
- 给出可执行的消融设置

> 本文件由 MockIdeaModule 生成，用于平台联调，不得作为科研材料引用。
"""


class MockResearchModule(MockModule):
    MODULE_ID = "RESEARCH"
    NAME = "Research Execution"
    ARTIFACT_TYPE = "RESEARCH_PACKAGE"
    FILENAME = "research_package.md"
    CAPABILITIES = ["research_planning", "method_design", "experiment_execution"]

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult:
        result = await super().run(request, context)
        table = "seed,reward_mean,overestimation_bias\n0,0.71,0.12\n1,0.69,0.14\n2,0.73,0.11\n"
        table_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="RESULT_TABLE",
            filename="results.csv",
            content=table,
            created_by_module=self.MODULE_ID,
            created_by_run=request.run_id,
        )
        result.output_artifacts.append(table_ref)
        result.findings.append(
            Finding(
                category="mock_experiment",
                severity="warning",
                description="[Mock] 实验数据为占位值，不是真实执行结果",
                evidence_artifact_ids=[table_ref.artifact_id],
                requires_action=False,
            )
        )
        return result

    def render(self, request: ModuleRequest) -> str:
        return f"""# Research Package（Mock）

任务：{request.task_description}

## 1. 方法
- 算法：Double Q-learning（示例）
- 对照：Q-learning
- 指标：overestimation bias、policy return

## 2. 实验配置
- seeds: 0,1,2
- 参数：num_actions=8, reward_noise_std=1.0

## 3. 结果
见同批次 `results.csv`（占位数据）。

## 4. 结论
- 待真实实验验证。
"""


class MockWritingModule(MockModule):
    MODULE_ID = "WRITING"
    NAME = "Scientific Writing"
    ARTIFACT_TYPE = "MANUSCRIPT"
    FILENAME = "manuscript.md"
    CAPABILITIES = ["outline", "drafting", "citation_check"]

    def render(self, request: ModuleRequest) -> str:
        inputs = ", ".join(a.artifact_id for a in request.input_artifacts) or "无"
        return f"""# 论文草稿（Mock）

标题：最大化偏差的实证分析（示例）

## Abstract
本文比较 Q-learning 与 Double Q-learning 的过估计偏差。[Mock 内容]

## 1. Introduction
研究问题来自输入材料：{inputs}

## 2. Method
- 环境：Gaussian bandit
- 算法：Q-learning / Double Q-learning

## 3. Experiments
| 指标 | Q-learning | Double Q-learning |
|---|---|---|
| bias | 0.18 | 0.11 |

[Mock] 表中数值为占位。

## 4. Conclusion
结论待真实实验支持。

## References
- [Mock] 无真实引用，真实模块禁止编造 DOI。
"""


class MockReviewModule(MockModule):
    MODULE_ID = "REVIEW"
    NAME = "Peer Review"
    ARTIFACT_TYPE = "REVIEW_REPORT"
    FILENAME = "review_report.md"
    CAPABILITIES = ["multi_reviewer", "decision", "revision_task"]

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult:
        decision = self._decide(request)
        result = await super().run(request, context)
        result.review_decision = decision
        result.metrics["decision"] = decision.value

        if decision is ReviewDecision.ACCEPT:
            result.findings.append(
                Finding(
                    category="review",
                    severity="info",
                    description="Mock 审稿通过",
                    confidence=0.2,
                )
            )
            result.summary = "Mock Review：accept"
            return result

        if decision is ReviewDecision.REJECT:
            result.summary = "Mock Review：reject，转人工决策"
            return result

        task = RevisionTask(
            target_module="RESEARCH",
            issue_category="experiment_support",
            priority="high",
            description="缺少消融实验与多随机种子对比",
            required_action="补充 num_actions 与 reward_noise_std 的消融，并报告 5 个种子的均值方差",
            acceptance_criteria=[
                "提供消融实验配置",
                "提供原始运行日志",
                "结论与数据一致",
            ],
            source_run_id=request.run_id,
            source_artifact_ids=[a.artifact_id for a in request.input_artifacts],
        )
        result.status = ModuleStatus.NEEDS_REVISION
        result.revision_tasks.append(task)
        result.findings.append(
            Finding(
                category="experiment_support",
                severity="major",
                description="实验结果不足以支持结论",
                evidence_artifact_ids=[a.artifact_id for a in request.input_artifacts],
                confidence=0.6,
                requires_action=True,
            )
        )
        result.metrics["revision_tasks"] = 1
        result.summary = f"Mock Review：{decision.value}"
        return result

    @staticmethod
    def _decide(request: ModuleRequest) -> ReviewDecision:
        forced = request.parameters.get("force_decision")
        if forced:
            return ReviewDecision(forced)
        if request.revision_round == 0:
            return ReviewDecision.MAJOR_REVISION
        return ReviewDecision.ACCEPT

    def render(self, request: ModuleRequest) -> str:
        decision = self._decide(request).value
        return f"""# Review Report（Mock）

稿件输入：{", ".join(a.artifact_id for a in request.input_artifacts) or "无"}
轮次：{request.revision_round}

## Reviewer A（方法）
- [Mock] baseline 缺失

## Reviewer B（实验）
- [Mock] 种子数量不足

## Editor Decision
- {decision}

> Mock 审稿不构成真实同行评审。
"""


MOCK_MODULE_CLASSES: dict[str, type[MockModule]] = {
    "IDEA": MockIdeaModule,
    "RESEARCH": MockResearchModule,
    "WRITING": MockWritingModule,
    "REVIEW": MockReviewModule,
}


def build_mock_registry() -> dict[str, MockModule]:
    return {module_id: cls() for module_id, cls in MOCK_MODULE_CLASSES.items()}


def mock_module(module_id: str) -> MockModule:
    return MOCK_MODULE_CLASSES[module_id]()


__all__ = [
    "MOCK_MODULE_CLASSES",
    "MockIdeaModule",
    "MockModule",
    "MockResearchModule",
    "MockReviewModule",
    "MockWritingModule",
    "build_mock_registry",
    "mock_module",
]
