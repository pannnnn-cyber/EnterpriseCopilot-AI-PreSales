"""Deterministic BANT lead scoring & 4-layer production guardrail engine.

Separates deterministic grading and safety gates from LLM generation so lead
prioritization and human-in-the-loop routing remain auditable and reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List
import re

MIN_CONFIDENCE_THRESHOLD = 0.75
MIN_RAG_SCORE_THRESHOLD = 0.72
S_GRADE_BUDGET_CNY = 100_000

COMPLIANCE_PATTERNS = [
    (r"(底价|五折|打折承诺|最低折扣)", "UNAUTHORIZED_DISCOUNT_REQUEST"),
    (r"(违约金|赔付条款|SLA\s*赔偿)", "SLA_PENALTY_COMMITMENT"),
    (r"(未发布路线图|内部排期承诺)", "UNANNOUNCED_ROADMAP"),
]


@dataclass
class ScoringDecision:
    lead_fingerprint: str
    company_name: str
    bant_hit_count: int
    lead_grade: str  # S / A / B / C / PENDING_CLARIFICATION
    needs_human_handoff: bool
    handoff_reasons: List[str]
    sla_target: str
    recommended_action: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def detect_compliance_flags(raw_text: str, existing_flags: List[str]) -> List[str]:
    flags = list(dict.fromkeys(existing_flags))
    for pattern, code in COMPLIANCE_PATTERNS:
        if re.search(pattern, raw_text, flags=re.IGNORECASE) and code not in flags:
            flags.append(code)
    return flags


def evaluate_lead(lead: Dict[str, Any], raw_text: str = "") -> ScoringDecision:
    bant = lead.get("bant", {})
    budget = bant.get("budget", {})
    authority = bant.get("authority", {})
    need = bant.get("need", {})
    timeline = bant.get("timeline", {})

    missing_fields: List[str] = lead.get("missing_fields", [])
    confidence = float(lead.get("confidence_score", 0.0))
    rag_score = float(lead.get("rag_top_score", 0.0))
    compliance_flags = detect_compliance_flags(raw_text, lead.get("compliance_flags", []))

    handoff_reasons: List[str] = []

    # Layer 1: Compliance hard gate
    if compliance_flags:
        handoff_reasons.append(f"COMPLIANCE_GATE:{','.join(compliance_flags)}")

    # Layer 2: Low confidence / weak RAG retrieval gate
    if confidence < MIN_CONFIDENCE_THRESHOLD:
        handoff_reasons.append(f"LOW_CONFIDENCE:{confidence:.2f}<{MIN_CONFIDENCE_THRESHOLD}")
    if rag_score < MIN_RAG_SCORE_THRESHOLD:
        handoff_reasons.append(f"LOW_RAG_SCORE:{rag_score:.2f}<{MIN_RAG_SCORE_THRESHOLD}")

    # Layer 3: Non-enterprise personal trial -> Grade C (self-serve)
    if need.get("is_enterprise") is False and not compliance_flags:
        return ScoringDecision(
            lead_fingerprint=lead["lead_fingerprint"],
            company_name=lead.get("company_name") or "个人/未提供企业名",
            bant_hit_count=0,
            lead_grade="C",
            needs_human_handoff=False,
            handoff_reasons=[],
            sla_target="自动答疑归档（无人工 SLA）",
            recommended_action="由 Agent 提供自助体验指南与公开文档，归档至 C 级线索池",
        )

    # Layer 4: Missing core BANT fields -> polite clarification instead of guessing
    if len(missing_fields) >= 2 and not compliance_flags:
        handoff_reasons.append(f"MISSING_BANT_FIELDS:{','.join(missing_fields)}")
        return ScoringDecision(
            lead_fingerprint=lead["lead_fingerprint"],
            company_name=lead.get("company_name") or "待补充企业名称",
            bant_hit_count=max(0, 4 - len(missing_fields)),
            lead_grade="PENDING_CLARIFICATION",
            needs_human_handoff=True,
            handoff_reasons=handoff_reasons,
            sla_target="自动追问 + 人工复核队列",
            recommended_action=f"生成低侵入式引导追问（补齐 {', '.join(missing_fields)}），暂缓定级 S/A",
        )

    # Deterministic BANT hit count
    budget_hit = bool(budget.get("is_clear")) and (budget.get("amount_cny_min") or 0) >= S_GRADE_BUDGET_CNY
    authority_hit = bool(authority.get("is_decision_maker_or_lead"))
    need_hit = bool(need.get("is_clear")) and bool(need.get("is_enterprise", True))
    timeline_hit = bool(timeline.get("within_quarter"))

    hits = sum([budget_hit, authority_hit, need_hit, timeline_hit])

    if hits >= 3 and budget_hit and authority_hit:
        grade = "S"
        sla = "30 分钟内响应（飞书红色加急卡片 @专属SA & 销售总监）"
        action = "自动生成《架构建议 + POC 推进排期表》草稿并触发 S 级飞书实时告警"
    elif hits >= 2 and need_hit:
        grade = "A"
        sla = "2 小时内电话建联（飞书橙色提醒卡片 @区域售前组）"
        action = "生成《行业标杆案例 + 需求澄清清单》供售前首轮深度沟通"
    elif hits >= 1:
        grade = "B"
        sla = "写入 CRM 纳入每周五商机简报"
        action = "发送产品白皮书与公开 Demo，转入中长期培育池"
    else:
        grade = "C"
        sla = "自动归档"
        action = "由 Agent 完成自助问答闭环"

    return ScoringDecision(
        lead_fingerprint=lead["lead_fingerprint"],
        company_name=lead.get("company_name") or "未命名企业客户",
        bant_hit_count=hits,
        lead_grade=grade,
        needs_human_handoff=len(handoff_reasons) > 0,
        handoff_reasons=handoff_reasons,
        sla_target=sla,
        recommended_action=(
            "命中边界守卫，阻断自动外发并附上下文转人工售前复核"
            if handoff_reasons
            else action
        ),
    )


if __name__ == "__main__":
    sample = {
        "lead_fingerprint": "ent_20261205_0089",
        "company_name": "某华东精密制造集团",
        "bant": {
            "budget": {"is_clear": True, "amount_cny_min": 200000, "summary": "年预算 20~35 万"},
            "authority": {"is_decision_maker_or_lead": True, "role": "IT 架构部经理"},
            "need": {"is_clear": True, "is_enterprise": True, "summary": "售后技术手册 RAG + 飞书打通"},
            "timeline": {"within_quarter": True, "summary": "2027 Q1 启动 PoC 验收"},
        },
        "confidence_score": 0.91,
        "rag_top_score": 0.86,
        "missing_fields": [],
        "compliance_flags": [],
    }
    print(evaluate_lead(sample).to_dict())
