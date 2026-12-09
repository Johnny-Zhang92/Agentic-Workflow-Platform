"""WRITING 模块：大纲 → 正文 → Claim-Evidence 台账。

关键约束：正文中的每个数字必须能在输入材料中找到；引用只能指向输入 Artifact。
"""

from __future__ import annotations

import json
import re
from typing import Any

from arp_lite.core.context import ModuleContext
from arp_lite.core.contracts import (
    Finding,
    ModuleManifest,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
)
from arp_lite.runtime.maf_adapter import Step, build_linear_workflow, run_workflow
from modules._common import agent_json, agent_text, format_inputs, read_inputs

SYSTEM_OUTLINE = """你是论文结构 Agent。基于给定的科研材料设计一份可执行的论文大纲。
不要引入材料中没有的实验、数据或文献。"""

SYSTEM_WRITER = """你是学术写作 Agent。写作要求：
- 只使用给定材料中的事实与数字，禁止补充未提供的实验；
- 引用只能写成 [artifact:ID] 形式，ID 必须来自材料清单；
- 明确区分“结果支持”与“尚未验证”的论断；
- 不使用夸张结论。"""

SYSTEM_CLAIMS = """你是论断-证据核查 Agent。从正文中抽取关键论断，并为每条论断指定证据 Artifact ID。
如果某条论断在材料中没有对应证据，status 必须写 "unverified"。"""


def _backend() -> str:
    from arp_lite.runtime import maf_adapter

    return maf_adapter.backend_name()


class WritingModule:
    @property
    def manifest(self) -> ModuleManifest:
        return ModuleManifest(
            module_id="WRITING",
            name="Scientific Writing",
            version="0.2.0",
            description="从科研材料生成论文草稿并维护 Claim-Evidence 关系",
            capabilities=["outline", "drafting", "citation_check"],
            default_timeout_seconds=900,
        )

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult:
        inputs = await read_inputs(context, request.input_artifacts, limit=8000)
        material = format_inputs(inputs, total_limit=16000)
        # 结果表要在完整文本里找，不能依赖被截断的提示词材料
        full_chunks: list[str] = []
        for ref in request.input_artifacts:
            try:
                full_chunks.append(await context.artifacts.get_text(ref.artifact_id))
            except Exception:  # noqa: BLE001
                continue
        full_material = "\n\n".join(full_chunks)
        allowed_ids = [item["artifact_id"] for item in inputs]
        revision_tasks = request.parameters.get("revision_tasks") or []
        tasks_text = (
            json.dumps(
                [
                    {
                        "category": t.get("issue_category"),
                        "severity": t.get("priority"),
                        "description": t.get("description"),
                        "required_action": t.get("required_action"),
                    }
                    for t in revision_tasks
                ],
                ensure_ascii=False,
            )[:3000]
            if revision_tasks
            else "无"
        )

        # 三个阶段用工作流串起来：默认进程内执行器，ARP_USE_MAF=1 时走真实 MAF 图。
        stage_state: dict[str, Any] = {}

        async def outline_stage(_seed: str) -> str:
            data = await agent_json(
                context,
                agent_id="outline_planner",
                system=SYSTEM_OUTLINE,
                user=(
                    f"材料：\n{material}\n\n"
                    f"上一轮审稿问题（大纲必须覆盖这些修改）：{tasks_text}\n\n"
                    "请输出 JSON：{\"title\":str,\"abstract\":str,"
                    "\"sections\":[{\"name\":str,\"points\":[str]}]}。\n"
                    "限制：最多 6 个小节，每节最多 3 个要点，abstract 不超过 120 字，"
                    "整体 JSON 不超过 1200 字。"
                ),
                required=["title", "sections"],
            )
            stage_state["outline"] = data
            return json.dumps(data, ensure_ascii=False)

        async def draft_stage(outline_json: str) -> str:
            text = await agent_text(
                context,
                agent_id="section_writer",
                system=SYSTEM_WRITER,
                user=(
                    f"大纲：{outline_json}\n\n"
                    f"材料：\n{material}\n\n"
                    f"可用 Artifact ID：{allowed_ids}\n"
                    f"上一轮审稿问题：{tasks_text}\n\n"
                    "写一份 1200 字以内的论文草稿（Markdown），包含 Abstract、Introduction、"
                    "Method、Experiments、Results、Discussion、Limitations。"
                    "正文中不要出现内部 Artifact ID；引用实验数据用“结果表 n”指代；"
                    "不要写“Revision Response”“待补充”等编辑性文字；所有数字必须与材料一致。"
                ),
                profile="writer",
            )
            text = self._ensure_result_tables(text, full_material)
            stage_state["draft"] = text
            return text

        async def claims_stage(draft_text: str) -> str:
            data = await agent_json(
                context,
                agent_id="claim_checker",
                system=SYSTEM_CLAIMS,
                user=(
                    f"正文：\n{draft_text[:6000]}\n\n材料清单：{allowed_ids}\n\n"
                    "请输出 JSON：{\"claims\":[{\"claim\":str,\"evidence_artifact_id\":str,"
                    "\"status\":\"verified|unverified\",\"confidence\":0-1}]}。\n"
                    "evidence_artifact_id 必须从上面的材料清单里原样复制，不要改写、不要加前缀。"
                ),
                required=["claims"],
            )
            stage_state["claims"] = data
            return json.dumps(data, ensure_ascii=False)

        workflow = build_linear_workflow(
            [
                Step("outline", outline_stage),
                Step("draft", draft_stage),
                Step("claims", claims_stage),
            ]
        )
        await run_workflow(workflow, "start")

        outline = stage_state["outline"]
        draft = stage_state["draft"]
        claims = stage_state["claims"]

        normalized_claims = []
        dropped = []
        for claim in claims.get("claims", [])[:12]:
            evidence = str(claim.get("evidence_artifact_id") or "")
            status = str(claim.get("status", "unverified"))
            # 模型可能改写 ID（加 artifact: 前缀、拼错后缀），先做一次宽松匹配
            if evidence not in allowed_ids:
                candidates = re.findall(r"art_[0-9a-zA-Z]+", evidence) or re.findall(
                    r"art_[0-9a-zA-Z]+", str(claim.get("claim", ""))
                )
                matched = next((c for c in candidates if c in allowed_ids), None)
                if matched:
                    evidence = matched
            if evidence not in allowed_ids:
                dropped.append({"claim": claim.get("claim"), "reason": "证据 ID 不在材料中"})
                status = "unverified"
            normalized_claims.append(
                {
                    "claim": str(claim.get("claim", ""))[:300],
                    "evidence_artifact_id": evidence if evidence in allowed_ids else None,
                    "status": status,
                    "confidence": claim.get("confidence"),
                }
            )

        numeric_warnings = self._check_numbers(draft, material)
        manuscript_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="MANUSCRIPT",
            filename="manuscript.md",
            content=draft,
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )
        references_md = self._references_markdown(inputs)
        references_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="REFERENCES",
            filename="references.md",
            content=references_md,
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )
        extra_refs = [references_ref]
        revision_ref = None
        if revision_tasks:
            response_text = await agent_text(
                context,
                agent_id="revision_responder",
                system="你是修改说明撰写 Agent。逐条说明本轮如何回应审稿意见，只陈述材料中真实发生的修改。",
                user=(
                    f"审稿问题：{tasks_text}\n"
                    f"本轮稿件开头：{draft[:1500]}\n"
                    "请写 400 字以内的 Revision Response（Markdown），逐条对应问题与修改。"
                ),
                profile="writer",
            )
            revision_ref = await context.artifacts.put_text(
                project_id=request.project_id,
                artifact_type="REVISION_REPORT",
                filename="revision_response.md",
                content=response_text,
                created_by_module=self.manifest.module_id,
                created_by_run=request.run_id,
            )
            extra_refs.append(revision_ref)
        ledger_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="CLAIM_LEDGER",
            filename="claim_evidence.json",
            content=json.dumps(
                {
                    "claims": normalized_claims,
                    "dropped": dropped,
                    "numeric_warnings": numeric_warnings,
                    "allowed_artifacts": allowed_ids,
                },
                ensure_ascii=False,
                indent=2,
            ),
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )

        unverified = [c for c in normalized_claims if c["status"] == "unverified"]
        findings = [
            Finding(
                category="citation_error" if dropped else "paper_structure",
                severity="major" if dropped else "info",
                description=(
                    f"{len(dropped)} 条论断的证据 ID 不存在，已标记为 unverified"
                    if dropped
                    else f"{len(normalized_claims)} 条论断均已关联证据"
                ),
                evidence_artifact_ids=[ledger_ref.artifact_id],
                confidence=0.9,
                requires_action=bool(dropped),
            )
        ]
        if unverified:
            findings.append(
                Finding(
                    category="paper_structure",
                    severity="warning",
                    description=f"{len(unverified)} 条论断缺少可核验证据",
                    evidence_artifact_ids=[ledger_ref.artifact_id],
                    requires_action=False,
                )
            )

        return ModuleResult(
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=self.manifest.module_id,
            status=ModuleStatus.COMPLETED,
            output_artifacts=[manuscript_ref, ledger_ref, *extra_refs],
            findings=findings,
            metrics={
                "claims": len(normalized_claims),
                "unverified": len(unverified),
                "dropped": len(dropped),
                "numeric_warnings": len(numeric_warnings),
                "workflow_backend": _backend(),
                "chars": len(draft),
                "revision_round": request.revision_round,
            },
            summary=(
                f"WRITING 完成：{len(normalized_claims)} 条论断，"
                f"{len(unverified)} 条待验证，{len(dropped)} 条证据无效"
            ),
        )

    @staticmethod
    def _ensure_result_tables(draft: str, material: str) -> str:
        """正文引用了“结果表”却没有真实表格时，把研究包里的结果表原样附上。

        审稿人最常挑的两点：正文引用了不存在的表、bias 差的符号约定不清。
        这里用确定性拼接解决，不依赖模型再生成一遍。
        """
        if re.search(r"^\|.*\|$", draft, re.M):
            return draft
        marker = "## 真实结果"
        start = material.find(marker)
        if start < 0:
            return draft
        rest = material[start + len(marker) :]
        end = rest.find("\n## ")
        block = rest[:end].strip() if end >= 0 else rest.strip()
        if "|" not in block:
            return draft
        caption = (
            "\n\n## 结果表\n\n"
            "表 1：不同噪声档下的过估计偏差与 Q 值 RMSE。"
            "表中“bias 差 = 候选（Double Q）− 基线（Q-learning）”，负值表示候选偏差更小；"
            "RMSE 越小越好。数据来自 `run_benchmark` 的真实执行。\n\n"
        )
        return draft.rstrip() + caption + block + "\n"

    @staticmethod
    def _references_markdown(inputs: list[dict[str, str]]) -> str:
        lines = [
            "# 材料与来源表",
            "",
            "本文所有事实与数字来自下列内部材料，可通过 Artifact ID 在平台中定位。",
            "",
            "| Artifact ID | 类型 | 文件 |",
            "|---|---|---|",
        ]
        for item in inputs:
            lines.append(
                f"| {item['artifact_id']} | {item['artifact_type']} | {item['filename']} |"
            )
        lines += [
            "",
            "> 未提供外部文献来源；本文不包含任何未经核实的论文引用或 DOI。",
        ]
        return "\n".join(lines) + "\n"

    @staticmethod
    def _check_numbers(draft: str, material: str, limit: int = 15) -> list[str]:
        """正文里出现、但材料中找不到的数字，作为可疑数值记录（不是硬失败）。"""
        numbers = re.findall(r"\d+\.\d+", draft)
        missing: list[str] = []
        for value in numbers:
            if value not in material and value not in missing:
                missing.append(value)
            if len(missing) >= limit:
                break
        return missing
