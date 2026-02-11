"""Demand Draft Generation Engine."""

from groq import Groq
from config.settings import settings
from database.postgres_client import PostgresClient
from models.data_models import (
    CaseModel, RetrievalResult, RuleEngineResult,
    DamageEstimate, ConflictReport, DemandDraft,
)


_client = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=settings.GROQ_API_KEY)
    return _client


def _build_precedents_context(retrieved: list[RetrievalResult]) -> str:
    if not retrieved:
        return "No comparable precedents found."
    lines = []
    for i, r in enumerate(retrieved[:10]):
        cite_info = f"Doc {r.document_id[:8]}..."
        if r.court_level:
            cite_info += f" ({r.court_level}"
            if r.case_year:
                cite_info += f", {r.case_year}"
            cite_info += ")"
        if r.settlement_amount:
            cite_info += f" - Settlement: ${r.settlement_amount:,.2f}"
        lines.append(f"  [{i+1}] {cite_info}")
        if r.chunk_text:
            lines.append(f"      Excerpt: {r.chunk_text[:300]}")
    return "\n".join(lines)


def _build_statutes_context(retrieved: list[RetrievalResult]) -> str:
    statutes = set()
    for r in retrieved:
        for s in r.statutes_cited:
            statutes.add(s)
    if not statutes:
        return "No specific statutes cited in precedents."
    return "Cited Statutes: " + ", ".join(sorted(statutes))


DRAFT_PROMPT = """You are a legal demand letter drafting system for personal injury cases.
Generate a professional demand letter with these sections:

1. **STATEMENT OF FACTS** - Summarize the case facts
2. **LIABILITY ANALYSIS** - Argue liability citing precedents and statutes
3. **DAMAGES ANALYSIS** - Detail economic and non-economic damages with computations
4. **DEMAND** - State the final demand amount with justification

Requirements:
- Every factual claim must reference a source (case document ID or statute)
- Dollar amounts must match the provided damage estimates
- The demand amount must not exceed the policy limit (if provided)
- Use formal legal language
- Include specific citations in the format [Doc: XXXX] or [Statute: XXXX]
- Be thorough but concise (aim for 2-3 pages)"""


def generate_draft(
    case: CaseModel,
    retrieved: list[RetrievalResult],
    rule_result: RuleEngineResult,
    damages: DamageEstimate,
    conflicts: ConflictReport,
) -> DemandDraft:
    """Generate a demand draft using all engine outputs."""
    precedents_ctx = _build_precedents_context(retrieved)
    statutes_ctx = _build_statutes_context(retrieved)
    demand_amount = damages.recommended_demand or rule_result.adjusted_damages or 0

    user_content = f"""Generate a demand letter for the following case:

**CASE DETAILS:**
- Jurisdiction: {case.jurisdiction or 'Not specified'}
- Injury Type: {case.injury_class or 'Not specified'}
- Negligence Type: {case.negligence_type or 'Not specified'}
- Plaintiff Fault: {case.fault_percentage or 0}%
- Medical Expenses: ${case.medical_total or 0:,.2f}
- Lost Wages: ${case.wage_loss or 0:,.2f}
- Policy Limit: ${case.policy_limit or 0:,.2f}

**RULE ENGINE ANALYSIS:**
- Eligible for Recovery: {rule_result.eligible}
- Fault Reduction: {rule_result.fault_reduction:.2f}
- Severity Multiplier: {rule_result.multiplier:.1f}x
- Adjusted Damages: ${rule_result.adjusted_damages or 0:,.2f}
{chr(10).join('- ' + n for n in rule_result.notes)}

**DAMAGE ESTIMATES:**
- Comparable Cases Found: {damages.comparable_count}
- 25th Percentile: ${damages.percentile_25 or 0:,.2f}
- Median (50th): ${damages.percentile_50 or 0:,.2f}
- 75th Percentile: ${damages.percentile_75 or 0:,.2f}
- Severity-Adjusted: ${damages.severity_adjusted or 0:,.2f}
- After Fault Reduction: ${damages.fault_adjusted or 0:,.2f}
- Recommended Demand: ${demand_amount:,.2f}
- Confidence: {damages.confidence:.0%}

**PRECEDENTS:**
{precedents_ctx}

**STATUTES:**
{statutes_ctx}

**CONFLICT NOTES:**
- {conflicts.hierarchy_resolution or 'No conflicts'}
- Confidence: {conflicts.confidence:.0%}
{chr(10).join('- ' + n for n in conflicts.notes)}

Generate the demand letter now. The demand amount should be ${demand_amount:,.2f}."""

    client = _get_client()
    response = client.chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {"role": "system", "content": DRAFT_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0.3,
        max_tokens=4000,
    )

    draft_content = response.choices[0].message.content.strip()

    precedents_used = list(set(r.document_id for r in retrieved[:10]))
    statutes_cited = list(set(s for r in retrieved for s in r.statutes_cited))

    draft = DemandDraft(
        case_id=case.case_id,
        draft_content=draft_content,
        demand_amount=demand_amount,
        confidence_score=damages.confidence * conflicts.confidence,
        precedents_used=precedents_used,
        statutes_cited=statutes_cited,
        conflicts_found=conflicts.hierarchy_resolution,
    )

    PostgresClient.execute(
        """
        INSERT INTO demand_drafts (draft_id, case_id, draft_content, demand_amount,
            confidence_score, precedents_used, statutes_cited, conflicts_found)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (draft_id) DO NOTHING
        """,
        (
            draft.draft_id, draft.case_id, draft.draft_content,
            draft.demand_amount, draft.confidence_score,
            draft.precedents_used, draft.statutes_cited,
            draft.conflicts_found,
        ),
    )

    return draft
