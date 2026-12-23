"""Feishu Bitable CRM & Interactive Alert Card RESTful API Client.

Demonstrates:
- Idempotent record payload construction via `lead_fingerprint`
- Exponential backoff retry policy (2s / 4s / 8s) for 429 / 5xx resilience
- Structured Feishu interactive alert card generation for S/A-grade leads
- Zero-dependency `--dry-run` mode for local verification without credentials
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict

from bant_scorer import ScoringDecision, evaluate_lead


class FeishuBitableClient:
    BASE_URL = "https://open.feishu.cn/open-apis"

    def __init__(
        self,
        tenant_access_token: str = "",
        app_token: str = "",
        table_id: str = "",
        webhook_url: str = "",
        dry_run: bool = True,
    ) -> None:
        self.tenant_access_token = tenant_access_token or os.getenv("FEISHU_TENANT_TOKEN", "t-demo-token")
        self.app_token = app_token or os.getenv("FEISHU_BITABLE_APP_TOKEN", "bascnDemoAppToken")
        self.table_id = table_id or os.getenv("FEISHU_BITABLE_TABLE_ID", "tblDemoLeadCRM")
        self.webhook_url = webhook_url or os.getenv("FEISHU_ALERT_WEBHOOK", "https://open.feishu.cn/open-apis/bot/v2/hook/demo")
        self.dry_run = dry_run

    def build_bitable_payload(self, lead: Dict[str, Any], decision: ScoringDecision) -> Dict[str, Any]:
        bant = lead.get("bant", {})
        grade_label = {
            "S": "S级-高优",
            "A": "A级-重点",
            "B": "B级-培育",
            "C": "C级-低优",
            "PENDING_CLARIFICATION": "待补充-人工复核",
        }.get(decision.lead_grade, decision.lead_grade)

        return {
            "fields": {
                "线索幂等键": decision.lead_fingerprint,
                "客户名称": decision.company_name,
                "线索等级": grade_label,
                "核心痛点": bant.get("need", {}).get("summary") or "待澄清",
                "预算区间": bant.get("budget", {}).get("summary") or "未明确",
                "对接角色": bant.get("authority", {}).get("role") or "未明确",
                "落地周期": bant.get("timeline", {}).get("summary") or "未明确",
                "抽取置信度": round(float(lead.get("confidence_score", 0.0)), 2),
                "需人工接管": "是" if decision.needs_human_handoff else "否",
                "建议跟进动作": decision.recommended_action,
            }
        }

    def build_alert_card(self, lead: Dict[str, Any], decision: ScoringDecision) -> Dict[str, Any]:
        template = "red" if decision.lead_grade == "S" else ("orange" if decision.lead_grade == "A" else "blue")
        status_banner = (
            f"触发兜底守卫: {', '.join(decision.handoff_reasons)}"
            if decision.needs_human_handoff
            else f"SLA 要求: {decision.sla_target}"
        )
        return {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {
                        "tag": "plain_text",
                        "content": f"[EnterpriseCopilot] {decision.lead_grade} 级商机通知 · {decision.company_name}",
                    },
                    "template": template,
                },
                "elements": [
                    {
                        "tag": "markdown",
                        "content": (
                            f"**幂等编号**：`{decision.lead_fingerprint}`\n"
                            f"**核心需求**：{lead.get('bant', {}).get('need', {}).get('summary', '待澄清')}\n"
                            f"**预算范围**：{lead.get('bant', {}).get('budget', {}).get('summary', '未明确')}\n"
                            f"**状态提示**：{status_banner}\n"
                            f"**建议动作**：{decision.recommended_action}"
                        ),
                    }
                ],
            },
        }

    def _post_with_retry(self, url: str, payload: Dict[str, Any], headers: Dict[str, str], max_retries: int = 3) -> Dict[str, Any]:
        if self.dry_run:
            return {"dry_run": True, "url": url, "payload": payload}

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        backoff_seconds = [2, 4, 8]
        for attempt in range(max_retries):
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                    time.sleep(backoff_seconds[attempt])
                    continue
                raise
        raise RuntimeError("Exceeded max retries for Feishu API request")

    def sync_lead(self, lead: Dict[str, Any], decision: ScoringDecision) -> Dict[str, Any]:
        bitable_url = f"{self.BASE_URL}/bitable/v1/apps/{self.app_token}/tables/{self.table_id}/records"
        headers = {
            "Authorization": f"Bearer {self.tenant_access_token}",
            "Content-Type": "application/json; charset=utf-8",
        }
        crm_res = self._post_with_retry(bitable_url, self.build_bitable_payload(lead, decision), headers)

        card_res = None
        if decision.lead_grade in ("S", "A") or decision.needs_human_handoff:
            card_res = self._post_with_retry(
                self.webhook_url,
                self.build_alert_card(lead, decision),
                {"Content-Type": "application/json; charset=utf-8"},
            )
        return {"crm_sync": crm_res, "alert_card": card_res}


def main() -> None:
    parser = argparse.ArgumentParser(description="EnterpriseCopilot Feishu CRM sync demo")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Print API payloads without network calls")
    args = parser.parse_args()

    demo_lead = {
        "lead_fingerprint": "ent_20261205_0089",
        "company_name": "某华东精密制造集团",
        "bant": {
            "budget": {"is_clear": True, "amount_cny_min": 200000, "summary": "年预算 20~35 万（明确）"},
            "authority": {"is_decision_maker_or_lead": True, "role": "IT 架构部经理（关键影响者）"},
            "need": {"is_clear": True, "is_enterprise": True, "summary": "售后技术手册 RAG 问答 + 飞书打通"},
            "timeline": {"within_quarter": True, "summary": "2027 Q1 启动 PoC 验收"},
        },
        "confidence_score": 0.91,
        "rag_top_score": 0.88,
        "missing_fields": [],
        "compliance_flags": [],
    }
    decision = evaluate_lead(demo_lead)
    client = FeishuBitableClient(dry_run=args.dry_run)
    result = client.sync_lead(demo_lead, decision)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
