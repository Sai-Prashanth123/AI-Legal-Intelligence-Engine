import re
from models.data_models import LegalMetadata


DEFENSE_KEYWORDS = {
    "Assumption of Risk": [r"(?i)assumption\s+of\s+risk", r"(?i)assumed\s+the\s+risk"],
    "Comparative Fault": [r"(?i)comparative\s+(fault|negligence)", r"(?i)plaintiff.*negligent"],
    "Pre-existing Condition": [r"(?i)pre-?existing\s+condition", r"(?i)prior\s+injur"],
    "Intervening Cause": [r"(?i)intervening\s+cause", r"(?i)superseding\s+cause"],
    "Statute of Limitations": [r"(?i)statute\s+of\s+limitations", r"(?i)time.?barred"],
    "Failure to Mitigate": [r"(?i)fail(ure|ed)\s+to\s+mitigate", r"(?i)duty\s+to\s+mitigate"],
    "Government Immunity": [r"(?i)sovereign\s+immunity", r"(?i)governmental?\s+immunity"],
    "Product Misuse": [r"(?i)product\s+misuse", r"(?i)misuse\s+of\s+(the\s+)?product"],
    "Lack of Causation": [r"(?i)lack\s+of\s+causation", r"(?i)no\s+proximate\s+cause"],
    "Release/Waiver": [r"(?i)release\s+and\s+waiver", r"(?i)signed\s+a?\s*waiver"],
}

SEVERITY_HIGH = [
    r"(?i)death", r"(?i)wrongful\s+death", r"(?i)traumatic\s+brain",
    r"(?i)spinal\s+cord", r"(?i)paralysis", r"(?i)paraplegia", r"(?i)quadriplegia",
    r"(?i)amputation", r"(?i)permanent\s+disabilit",
]
SEVERITY_MEDIUM = [
    r"(?i)fracture", r"(?i)herniat", r"(?i)torn\s+(ligament|meniscus|rotator)",
    r"(?i)surger", r"(?i)concussion", r"(?i)internal\s+(bleeding|injur)",
    r"(?i)burn", r"(?i)disfigur",
]
SEVERITY_LOW = [
    r"(?i)soft\s+tissue", r"(?i)sprain", r"(?i)strain", r"(?i)whiplash",
    r"(?i)contusion", r"(?i)bruise", r"(?i)minor\s+injur",
]

AUTHORITY_MAP = {
    "Supreme Court": 1.0,
    "Federal Circuit": 0.85,
    "Appellate": 0.7,
    "Federal District": 0.55,
    "Trial Court": 0.4,
}


def _detect_defense_patterns(text: str) -> list[str]:
    found = []
    for pattern_name, regexes in DEFENSE_KEYWORDS.items():
        for regex in regexes:
            if re.search(regex, text):
                found.append(pattern_name)
                break
    return found


def _compute_severity_score(text: str) -> float:
    for pattern in SEVERITY_HIGH:
        if re.search(pattern, text):
            return 0.9
    for pattern in SEVERITY_MEDIUM:
        if re.search(pattern, text):
            return 0.6
    for pattern in SEVERITY_LOW:
        if re.search(pattern, text):
            return 0.3
    return 0.5


def _compute_authority_score(court_level: str) -> float:
    return AUTHORITY_MAP.get(court_level, 0.5)


def enhance_metadata(metadata: LegalMetadata, text: str) -> LegalMetadata:
    """Enhance metadata with defense patterns, severity scoring, and authority scoring."""
    detected_defenses = _detect_defense_patterns(text)
    existing = set(metadata.defense_patterns)
    for d in detected_defenses:
        if d not in existing:
            metadata.defense_patterns.append(d)

    if metadata.severity_score is None:
        metadata.severity_score = _compute_severity_score(text)

    if metadata.authority_score is None and metadata.court_level:
        metadata.authority_score = _compute_authority_score(metadata.court_level)

    return metadata
