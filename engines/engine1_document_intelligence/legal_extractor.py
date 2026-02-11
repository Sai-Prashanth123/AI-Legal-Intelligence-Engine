import json
from groq import Groq
from config.settings import settings
from models.data_models import LegalMetadata


_client = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=settings.GROQ_API_KEY)
    return _client


EXTRACTION_PROMPT = """You are a legal document analysis system. Extract structured metadata from this legal document text.

Return a JSON object with these fields:
- jurisdiction (string): state or federal jurisdiction, e.g. "California", "Federal - 9th Circuit"
- court_level (string): one of "Supreme Court", "Appellate", "Trial Court", "Federal District", "Federal Circuit"
- case_year (integer): year the case was decided
- injury_class (string): type of injury, e.g. "Traumatic Brain Injury", "Soft Tissue", "Spinal Cord", "Wrongful Death", "Orthopedic"
- negligence_regime (string): one of "Pure Comparative", "Modified Comparative 50%", "Modified Comparative 51%", "Contributory", "Strict Liability"
- statutes_cited (list of strings): statute references cited, e.g. ["Cal. Civ. Code § 1714", "42 U.S.C. § 1983"]
- settlement_amount (number or null): settlement or verdict amount in USD if mentioned
- precedent_status (string): one of "Good Law", "Overruled", "Distinguished", "Modified"
- authority_score (number 0-1): how authoritative this document is (1.0 = Supreme Court binding precedent)
- fault_percentage (number or null): plaintiff fault percentage if mentioned
- defense_patterns (list of strings): defense strategies mentioned, e.g. ["Assumption of Risk", "Comparative Fault", "Pre-existing Condition"]
- severity_score (number 0-1): injury severity (1.0 = catastrophic/death)

If a field cannot be determined from the text, use null for optional fields or empty list for arrays.
Return ONLY valid JSON, no markdown formatting."""


def extract_metadata(text: str) -> LegalMetadata:
    """Use Groq LLM to extract structured legal metadata from document text."""
    truncated = text[:12000]

    client = _get_client()
    response = client.chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {"role": "system", "content": EXTRACTION_PROMPT},
            {"role": "user", "content": f"Extract metadata from this legal document:\n\n{truncated}"},
        ],
        temperature=0.1,
        max_tokens=1500,
    )

    raw = response.choices[0].message.content.strip()

    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {}

    return LegalMetadata(
        jurisdiction=data.get("jurisdiction"),
        court_level=data.get("court_level"),
        case_year=data.get("case_year"),
        injury_class=data.get("injury_class"),
        negligence_regime=data.get("negligence_regime"),
        statutes_cited=data.get("statutes_cited") or [],
        settlement_amount=data.get("settlement_amount"),
        precedent_status=data.get("precedent_status"),
        authority_score=data.get("authority_score"),
        fault_percentage=data.get("fault_percentage"),
        defense_patterns=data.get("defense_patterns") or [],
        severity_score=data.get("severity_score"),
    )
