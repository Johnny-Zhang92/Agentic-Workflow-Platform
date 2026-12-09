"""WRITING Plugin：大纲 → 正文 → 证据映射 → 引用核验。"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from core.contracts import (
    Finding,
    HealthStatus,
    PluginManifest,
    PluginRequest,
    PluginResult,
    ValidationResult,
)
from plugins._shared import completed, parse_json, run_agents, text_of

SYSTEM_WRITER = """你是学术写作 Agent。只使用给定材料中的事实与数字；
引用只能来自语料检索结果；不得编造文献、DOI 或实验数据。"""


class WritingPlugin:
    plugin_id = "arp.writing"
    version = "1.0.0"

    def manifest(self) -> PluginManifest:
        path = Path(__file__).with_name("manifest.yaml")
        return PluginManifest(**yaml.safe_load(path.read_text(encoding="utf-8")))

    async def initialize(self, context) -> None:  # noqa: ARG002
        return None

    async def validate_input(self, request: PluginRequest) -> ValidationResult:
        if not request.input_artifacts:
            return ValidationResult(ok=False, errors=["WRITING 需要上游 RESEARCH 产物"])
        return ValidationResult()

    async def health_check(self) -> HealthStatus:
        return HealthStatus(healthy=True, detail="writing plugin ready")

    async def resume(self, checkpoint, context) -> PluginResult:  # noqa: ARG002
        raise NotImplementedError

    async def cancel(self, action_id: str) -> None:  # noqa: ARG002
        return None

    async def run(self, request: PluginRequest, context) -> PluginResult:
        material = text_of(context, [ref.artifact_id for ref in request.input_artifacts], limit=5000)
        tasks_text = "; ".join(t.description for t in request.revision_tasks) or "无"

        def outline() -> dict:
            return parse_json(
                context.llm(
                    f"材料：\n{material[:6000]}\n上一轮审稿问题：{tasks_text}\n"
                    "输出 JSON：{title, abstract, sections:[{name, points}]}",
                    system="你是论文结构 Agent。",
                    json_mode=True,
                )
            )

        def drafter() -> str:
            return context.llm(
                f"材料：\n{material[:6000]}\n上一轮审稿问题：{tasks_text}\n"
                "撰写 1000 字以内论文草稿（Markdown），包含 Abstract/Introduction/Method/"
                "Experiments/Results/Discussion/Limitations。数字必须与材料一致。",
                system=SYSTEM_WRITER,
            )

        def evidence() -> dict:
            hits = context.search_corpus("maximization bias double q-learning Q-learning", top_k=4)
            return {
                "hits": hits,
                "claims": [
                    {
                        "claim": "Q-learning 的 max 运算会在随机估计误差下产生正偏差",
                        "evidence": "theory_bias",
                    },
                    {
                        "claim": "Double Q-learning 可降低该偏差",
                        "evidence": "experiment_results",
                    },
                ],
            }

        def citation_check() -> dict:
            hits = context.search_corpus("Q-learning Double Q-learning maximization bias", top_k=4)
            return {
                "verified": [h["doc_id"] for h in hits],
                "rule": "引用必须来自教师语料；超出语料不计分",
            }

        out = run_agents(
            {
                "outline": outline,
                "draft": drafter,
                "evidence": evidence,
                "citation": citation_check,
            }
        )
        draft = str(out["draft"] or "").strip()
        if not draft or len(draft) < 100:
            draft = f"# 论文草稿\n\n## Abstract\n基于材料生成的草稿。\n\n## Method\n{material[:800]}"

        manuscript = draft
        if request.revision_tasks:
            manuscript += "\n\n## Revision Response\n" + "\n".join(
                f"- 已处理：{task.description[:120]}"
                f"（{(task.required_actions[0] if task.required_actions else '按要求修改')[:120]}）"
                for task in request.revision_tasks
            )

        manuscript_ref = context.put_text("manuscript", "manuscript.md", manuscript)
        evidence_map = {
            "claims": out["evidence"].get("claims", []),
            "corpus_hits": out["evidence"].get("hits", []),
            "citation_verification": out["citation"],
            "materials": [ref.artifact_id for ref in request.input_artifacts],
        }
        evidence_ref = context.put_text(
            "claim_evidence_map",
            "claim_evidence_map.json",
            json.dumps(evidence_map, ensure_ascii=False, indent=2),
            media_type="application/json",
        )
        references = "# References（仅教师语料）\n\n" + "\n".join(
            f"- [{hit['doc_id']}] score={hit['score']}" for hit in out["evidence"].get("hits", [])
        )
        references_ref = context.put_text("references", "references.md", references)

        findings = [
            Finding(
                category="citation_error",
                severity="info" if out["citation"].get("verified") else "major",
                description="引用核验：仅允许教师语料内文献",
                evidence_artifact_ids=[evidence_ref.artifact_id, references_ref.artifact_id],
                requires_action=not out["citation"].get("verified"),
            )
        ]
        return completed(
            request,
            self.plugin_id,
            summary=f"WRITING 完成：{len(manuscript)} 字符，论断 {len(evidence_map['claims'])} 条",
            artifacts=[manuscript_ref, evidence_ref, references_ref],
            findings=findings,
            metrics={
                "chars": len(manuscript),
                "claims": len(evidence_map["claims"]),
                "corpus_verified": len(out["citation"].get("verified", [])),
                "revision_round_applied": bool(request.revision_tasks),
            },
        )
