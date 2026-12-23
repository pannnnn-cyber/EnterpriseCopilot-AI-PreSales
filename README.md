<div align="center">

# EnterpriseCopilot: ToB AI Pre-Sales RAG & CRM Delivery System

**基于 RAG 混合检索知识库、Coze / Dify 智能体工作流与飞书多维表格 CRM 双向集成的 ToB 智能售前交付方案**

[![Role](https://img.shields.io/badge/Role-AI%20Solutions%20Lead%20(Independent)-1E3A8A?style=flat-square)](#)
[![BANT Accuracy](https://img.shields.io/badge/BANT%20Accuracy-89.0%25%20(N%3D100)-059669?style=flat-square)](#)
[![Efficiency](https://img.shields.io/badge/Lead%20Prep%20Time--65%25-2563EB?style=flat-square)](#)
[![Hallucination](https://img.shields.io/badge/Hallucination%20Rate-%3C3%25-0284C7?style=flat-square)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate?style=flat-square)](LICENSE)

📄 **[点击查看完整 PDF 白皮书：《EnterpriseCopilot ToB 智能售前落地方案白皮书》](./docs/EnterpriseCopilot_ToB智能售前落地方案白皮书.pdf)**

</div>

---

## 1. Business Problem & Solution Overview | 业务痛点与方案总览

In ToB enterprise pre-sales, Solution Architects (SA/FDE) spend excessive time on low-leverage tasks:
1. **Fragmented Technical Docs**: Product whitepapers, API references, and compliance FAQs are scattered across drives (15–25 min manual search per technical inquiry).
2. **LLM Hallucination Risk**: Vanilla LLMs fabricate deployment specs, QPS limits, or pricing commitments (>25% hallucination rate).
3. **Unstructured Lead Triage**: Colloquial inbound inquiries take ~28.5 min/lead to manually extract BANT criteria, update CRM, and draft initial follow-up plans.

**EnterpriseCopilot** solves this end-to-end by combining **hybrid-search RAG with strict citation guardrails**, **structured BANT extraction & deterministic S/A/B/C lead grading**, and **bidirectional Feishu Bitable CRM API integration**.

| Evaluation Metric | As-Is Baseline | EnterpriseCopilot (N=100) | Impact |
| :--- | :---: | :---: | :--- |
| **BANT Key-Tag Extraction Accuracy** | Manual (~22% missing) | **89.0%** | Structured CRM assets for funnel attribution |
| **Avg. Lead Triage & Plan Prep Time** | 28.5 min / lead | **9.8 min / lead** | **-65.6% time reduction** |
| **Technical QA Hallucination Rate** | >25% (raw LLM) | **2.8%** | Citation-enforced (`[Doc-Section]`) + refusal gate |
| **High-Priority (S/A) Alert Latency** | 2–6 hours | **< 1 minute** | Real-time Feishu interactive card @owner |

---

## 2. System Architecture | 系统总体架构

```mermaid
flowchart LR
    subgraph L1["1. Multi-Channel Ingestion"]
        A1["Feishu Bot Chat"]
        A2["Web Form / Email Webhook"]
        A3["Pre-Sales Meeting Notes"]
    end

    subgraph L2["2. EnterpriseCopilot Engine (Coze / Dify)"]
        B1["Intent Router & Query Rewrite"]
        B2["Hybrid RAG (0.7 Dense + 0.3 BM25 + Rerank)"]
        B3["BANT Extractor (Strict JSON Schema)"]
        B4["Deterministic S/A/B/C Scorer"]
        B5["4-Layer Confidence & Compliance Guardrail"]
        B1 --> B2 --> B3 --> B4 --> B5
    end

    subgraph L3["3. Enterprise CRM & Delivery"]
        C1["Feishu Bitable CRM (RESTful API)"]
        C2["Feishu Alert Card (@SA / Director)"]
        C3["Human-in-the-Loop Feedback & Eval Log"]
    end

    A1 & A2 & A3 --> B1
    B5 -->|"Confidence >= 0.75"| C1
    B5 -->|"S/A Priority"| C2
    B5 -->|"Low Confidence / Missing >=2"| C3
    C1 -.->|"Manual Label Corrections"| C3
```

---

## 3. RAG Anti-Hallucination & Guardrail Engineering | RAG 调优与四层兜底

- **Semantic Chunking**: Markdown header-aware chunking (`512 tokens` max, `64 tokens` overlap); comparison tables kept intact.
- **Hybrid Retrieval + Rerank**: `0.7` dense vector similarity + `0.3` BM25 keyword retrieval (Top-15) &rarr; Rerank Top-5.
- **Hard Similarity Gate**: Chunks with `score < 0.72` are dropped; zero-hit queries trigger safe refusal + human handoff.
- **4-Layer Production Guardrails** (implemented in [`src/bant_scorer.py`](./src/bant_scorer.py)):
  1. **Missing Field Check**: BANT missing &ge; 2 fields &rarr; generate polite follow-up questions instead of guessing.
  2. **Confidence Gate**: `confidence_score < 0.75` or `rag_top_score < 0.72` &rarr; block auto-send & route to human review card.
  3. **API Resilience**: Exponential backoff retry (`2s / 4s / 8s`) + `lead_fingerprint` idempotency against Feishu 429/5xx.
  4. **Commercial Compliance Gate**: Regex & keyword blocker for unauthorized discounts, SLA penalty guarantees, or unannounced roadmaps.

---

## 4. Repository Structure | 仓库目录

```text
EnterpriseCopilot-AI-PreSales/
├── docs/
│   └── EnterpriseCopilot_ToB智能售前落地方案白皮书.pdf   # 完整 6 页方案白皮书（含架构图/评测报告/ROI）
├── prompts/
│   ├── rag_qa_system_prompt.md                          # RAG 溯源与防幻觉 System Prompt 规范
│   └── bant_extractor_prompt.md                         # BANT 结构化抽取与本土隐喻 Few-Shot Prompt
├── schemas/
│   └── bant_lead_schema.json                            # 强约束 JSON Schema (Draft-07)
├── src/
│   ├── bant_scorer.py                                   # 确定性 S/A/B/C 分级与四层容灾守卫引擎
│   └── feishu_bitable_client.py                         # 飞书多维表格 RESTful API 客户端（含幂等/重试/Dry-Run）
├── eval/
│   ├── benchmark_sample_cases.json                      # 多场景与边界对抗评测样本集
│   └── run_eval.py                                      # 端到端分级与兜底回归测试脚本
├── .env.example
└── LICENSE
```

---

## 5. Quick Start (Run Locally Without External Keys) | 本地快速验证

Requires **Python 3.10+** (zero third-party dependencies needed for core scorer & dry-run demos):

```bash
# 1. Run deterministic BANT grading & 4-layer guardrail regression suite
python eval/run_eval.py

# 2. Simulate Feishu Bitable CRM API payload + interactive alert card (dry-run mode)
python src/feishu_bitable_client.py --dry-run
```

---

## Author

**Pan Ziheng (潘子恒)** · B.Sc. Computer Science, Universiti Putra Malaysia (UPM) · `2902010500@qq.com`
