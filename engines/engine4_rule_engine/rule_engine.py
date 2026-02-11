"""Deterministic Legal Rule Engine — Pure Python, NO LLM."""

from models.data_models import CaseModel, RuleEngineResult


NEGLIGENCE_RULES = {
    "Pure Comparative": {"threshold": 100, "bar": False},
    "Modified Comparative 50%": {"threshold": 50, "bar": True},
    "Modified Comparative 51%": {"threshold": 51, "bar": True},
    "Contributory": {"threshold": 1, "bar": True},
    "Strict Liability": {"threshold": 100, "bar": False},
}

SEVERITY_MULTIPLIERS = {
    (0.0, 0.2): 1.5,
    (0.2, 0.4): 2.0,
    (0.4, 0.6): 3.0,
    (0.6, 0.8): 4.0,
    (0.8, 1.01): 5.0,
}

STATUTORY_CAPS = {
    "California": None,
    "Texas": 750_000,
    "Florida": None,
    "Colorado": 642_180,
    "Virginia": 2_550_000,
    "Maryland": 920_000,
    "Ohio": 500_000,
    "Michigan": 500_000,
    "New York": None,
    "Illinois": None,
}


def _check_eligibility(case: CaseModel) -> tuple[bool, str]:
    neg_type = case.negligence_type or "Pure Comparative"
    fault = case.fault_percentage or 0
    rule = NEGLIGENCE_RULES.get(neg_type, NEGLIGENCE_RULES["Pure Comparative"])
    if rule["bar"] and fault >= rule["threshold"]:
        return False, f"Plaintiff barred: {fault}% fault exceeds {neg_type} threshold ({rule['threshold']}%)"
    return True, f"Eligible under {neg_type} (fault: {fault}%)"


def _compute_fault_reduction(case: CaseModel) -> float:
    fault = case.fault_percentage or 0
    neg_type = case.negligence_type or "Pure Comparative"
    if neg_type == "Strict Liability":
        return 1.0
    return max(1.0 - (fault / 100.0), 0.0)


def _get_multiplier(severity: float) -> float:
    for (low, high), mult in SEVERITY_MULTIPLIERS.items():
        if low <= severity < high:
            return mult
    return 2.0


def _get_statutory_cap(jurisdiction: str) -> float | None:
    if not jurisdiction:
        return None
    cap = STATUTORY_CAPS.get(jurisdiction)
    if cap is not None:
        return cap
    for state, state_cap in STATUTORY_CAPS.items():
        if state.lower() in jurisdiction.lower():
            return state_cap
    return None


def _apply_policy_cap(amount: float, policy_limit: float | None) -> float:
    if policy_limit and amount > policy_limit:
        return policy_limit
    return amount


def apply_rules(case: CaseModel, damage_base: float | None = None) -> RuleEngineResult:
    """Apply all deterministic legal rules to a case."""
    notes = []

    eligible, eligibility_note = _check_eligibility(case)
    notes.append(eligibility_note)

    if not eligible:
        return RuleEngineResult(
            eligible=False,
            negligence_type=case.negligence_type,
            fault_percentage=case.fault_percentage,
            fault_reduction=0.0,
            notes=notes,
        )

    medical = case.medical_total or 0
    wages = case.wage_loss or 0
    base = damage_base if damage_base is not None else (medical + wages)
    notes.append(f"Base damages: ${base:,.2f} (medical: ${medical:,.2f} + wages: ${wages:,.2f})")

    severity = case.severity_score or 0.5
    multiplier = _get_multiplier(severity)
    adjusted = base * multiplier
    notes.append(f"Severity multiplier: {multiplier}x (severity: {severity:.2f}) -> ${adjusted:,.2f}")

    fault_reduction = _compute_fault_reduction(case)
    adjusted = adjusted * fault_reduction
    notes.append(f"Fault reduction: {fault_reduction:.2f} ({case.fault_percentage or 0}% fault) -> ${adjusted:,.2f}")

    statutory_cap = _get_statutory_cap(case.jurisdiction or "")
    if statutory_cap and adjusted > statutory_cap:
        economic = medical + wages
        non_economic = adjusted - economic
        if non_economic > statutory_cap:
            adjusted = economic + statutory_cap
            notes.append(f"Statutory cap applied: ${statutory_cap:,.2f} on non-economic -> ${adjusted:,.2f}")

    policy_cap = case.policy_limit
    final = _apply_policy_cap(adjusted, policy_cap)
    if policy_cap and final < adjusted:
        notes.append(f"Policy limit cap: ${policy_cap:,.2f} -> ${final:,.2f}")

    return RuleEngineResult(
        eligible=True,
        negligence_type=case.negligence_type,
        fault_percentage=case.fault_percentage,
        fault_reduction=fault_reduction,
        multiplier=multiplier,
        statutory_cap=statutory_cap,
        policy_cap=policy_cap,
        adjusted_damages=final,
        notes=notes,
    )
