import json
from groq import Groq
from config.settings import settings
from models.data_models import CaseModel
from engines.engine1_document_intelligence.ocr_extractor import extract_text
from database.postgres_client import PostgresClient


_client = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=settings.GROQ_API_KEY)
    return _client


CASE_EXTRACTION_PROMPT = """You are a legal case analysis system. Extract structured information from this personal injury case file.

Return a JSON object with these fields:
- jurisdiction (string): state or federal jurisdiction
- injury_class (string): type of injury, e.g. "Traumatic Brain Injury", "Soft Tissue", "Spinal Cord", "Orthopedic", "Wrongful Death"
- severity_score (number 0-1): injury severity (1.0 = catastrophic/death)
- negligence_type (string): one of "Pure Comparative", "Modified Comparative 50%", "Modified Comparative 51%", "Contributory", "Strict Liability"
- fault_percentage (number 0-100): estimated plaintiff fault percentage
- medical_total (number): total medical expenses in USD
- wage_loss (number): total lost wages in USD
- policy_limit (number): insurance policy limit in USD if mentioned
- defense_patterns (list of strings): anticipated defense strategies

If a field cannot be determined, use null. Return ONLY valid JSON."""


def extract_case(pdf_path: str) -> CaseModel:
    """Extract structured case information from a case PDF file."""
    raw_text, page_count, confidence = extract_text(pdf_path)

    if not raw_text.strip():
        raise ValueError("Could not extract text from case PDF")

    client = _get_client()
    truncated = raw_text[:12000]

    response = client.chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {"role": "system", "content": CASE_EXTRACTION_PROMPT},
            {"role": "user", "content": f"Extract case details:\n\n{truncated}"},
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

    case = CaseModel(
        filename=pdf_path.split("\\")[-1].split("/")[-1],
        jurisdiction=data.get("jurisdiction"),
        injury_class=data.get("injury_class"),
        severity_score=data.get("severity_score"),
        negligence_type=data.get("negligence_type"),
        fault_percentage=data.get("fault_percentage"),
        medical_total=data.get("medical_total"),
        wage_loss=data.get("wage_loss"),
        policy_limit=data.get("policy_limit"),
        defense_patterns=data.get("defense_patterns") or [],
        raw_text=raw_text,
    )

    PostgresClient.execute(
        """
        INSERT INTO cases (case_id, filename, jurisdiction, injury_class, severity_score,
            negligence_type, fault_percentage, medical_total, wage_loss, policy_limit,
            defense_patterns, raw_text)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (case_id) DO NOTHING
        """,
        (
            case.case_id, case.filename, case.jurisdiction, case.injury_class,
            case.severity_score, case.negligence_type, case.fault_percentage,
            case.medical_total, case.wage_loss, case.policy_limit,
            case.defense_patterns, case.raw_text,
        ),
    )

    return case
