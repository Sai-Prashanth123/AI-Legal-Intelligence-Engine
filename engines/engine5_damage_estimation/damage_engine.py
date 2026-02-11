"""Statistical Damage Estimation Engine."""

import numpy as np
from database.postgres_client import PostgresClient
from models.data_models import CaseModel, RuleEngineResult, DamageEstimate


CPI_BY_YEAR = {
    2024: 1.000, 2023: 1.032, 2022: 1.065, 2021: 1.112,
    2020: 1.143, 2019: 1.157, 2018: 1.185, 2017: 1.210,
    2016: 1.232, 2015: 1.247, 2014: 1.267, 2013: 1.287,
    2012: 1.308, 2011: 1.340, 2010: 1.362,
}


def _get_cpi_factor(year: int) -> float:
    if year in CPI_BY_YEAR:
        return CPI_BY_YEAR[year]
    if year > 2024:
        return 1.0
    if year < 2010:
        return 1.362 * (1.03 ** (2010 - year))
    return 1.0


def _query_comparables(case: CaseModel) -> list[dict]:
    conditions = []
    params = []
    if case.jurisdiction:
        conditions.append("lm.jurisdiction = %s")
        params.append(case.jurisdiction)
    if case.injury_class:
        conditions.append("lm.injury_class = %s")
        params.append(case.injury_class)

    where = " AND ".join(conditions) if conditions else "1=1"
    rows = PostgresClient.execute(
        f"""
        SELECT lm.settlement_amount, lm.case_year, lm.severity_score,
               lm.jurisdiction, lm.injury_class
        FROM legal_metadata lm
        WHERE {where}
          AND lm.settlement_amount IS NOT NULL
          AND lm.settlement_amount > 0
        ORDER BY lm.case_year DESC
        LIMIT 100
        """,
        tuple(params) if params else None,
    )
    return [dict(r) for r in (rows or [])]


def _normalize_for_inflation(comparables: list[dict]) -> list[float]:
    adjusted = []
    for comp in comparables:
        amount = float(comp.get("settlement_amount", 0))
        year = comp.get("case_year") or 2020
        factor = _get_cpi_factor(year)
        adjusted.append(amount * factor)
    return adjusted


def _compute_percentiles(amounts: list[float]) -> tuple[float, float, float]:
    if not amounts:
        return 0, 0, 0
    arr = np.array(amounts)
    return (
        float(np.percentile(arr, 25)),
        float(np.percentile(arr, 50)),
        float(np.percentile(arr, 75)),
    )


def _severity_adjustment(base: float, case_severity: float, avg_severity: float) -> float:
    if avg_severity <= 0:
        return base
    ratio = case_severity / max(avg_severity, 0.1)
    ratio = max(0.5, min(ratio, 2.0))
    return base * ratio


def estimate_damages(case: CaseModel, rule_result: RuleEngineResult) -> DamageEstimate:
    """Estimate damages based on comparable settlements and case factors."""
    comparables = _query_comparables(case)

    if not comparables:
        return DamageEstimate(
            comparable_count=0,
            recommended_demand=rule_result.adjusted_damages,
            confidence=0.3,
        )

    adjusted_amounts = _normalize_for_inflation(comparables)
    p25, p50, p75 = _compute_percentiles(adjusted_amounts)

    severities = [float(c.get("severity_score", 0.5)) for c in comparables if c.get("severity_score")]
    avg_severity = np.mean(severities) if severities else 0.5

    case_severity = case.severity_score or 0.5
    severity_adjusted = _severity_adjustment(p50, case_severity, avg_severity)
    fault_adjusted = severity_adjusted * rule_result.fault_reduction

    capped = fault_adjusted
    if rule_result.statutory_cap and capped > rule_result.statutory_cap:
        medical = case.medical_total or 0
        wages = case.wage_loss or 0
        economic = medical + wages
        non_economic = capped - economic
        if non_economic > rule_result.statutory_cap:
            capped = economic + rule_result.statutory_cap

    if rule_result.policy_cap and capped > rule_result.policy_cap:
        capped = rule_result.policy_cap

    confidence = min(len(comparables) / 10, 1.0)

    return DamageEstimate(
        comparable_count=len(comparables),
        percentile_25=round(p25, 2),
        percentile_50=round(p50, 2),
        percentile_75=round(p75, 2),
        severity_adjusted=round(severity_adjusted, 2),
        fault_adjusted=round(fault_adjusted, 2),
        capped_amount=round(capped, 2),
        recommended_demand=round(capped, 2),
        confidence=round(confidence, 2),
    )
