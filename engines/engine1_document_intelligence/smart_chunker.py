import json
import re
from groq import Groq
from config.settings import settings
from models.data_models import ChunkModel, LegalMetadata


_client = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=settings.GROQ_API_KEY)
    return _client


SECTION_PATTERNS = [
    (r"(?i)\b(FACTS|STATEMENT OF FACTS|FACTUAL BACKGROUND)\b", "Facts"),
    (r"(?i)\b(RULE|LEGAL STANDARD|APPLICABLE LAW|STANDARD OF REVIEW)\b", "Rule"),
    (r"(?i)\b(ANALYSIS|DISCUSSION|APPLICATION|REASONING)\b", "Analysis"),
    (r"(?i)\b(HOLDING|CONCLUSION|ORDER|JUDGMENT|DISPOSITION|VERDICT)\b", "Holding"),
    (r"(?i)\b(DAMAGES|DAMAGE ASSESSMENT|COMPENSATION)\b", "Analysis"),
]

MAX_CHUNK_SIZE = 1500
MIN_CHUNK_SIZE = 100


def _split_into_paragraphs(text: str) -> list[str]:
    paragraphs = re.split(r"\n\s*\n", text)
    return [p.strip() for p in paragraphs if p.strip()]


def _classify_section(text: str) -> str:
    for pattern, label in SECTION_PATTERNS:
        if re.search(pattern, text[:200]):
            return label
    return "Other"


def _llm_classify_chunks(chunks_text: list[str]) -> list[str]:
    if not chunks_text:
        return []

    batch = chunks_text[:20]
    numbered = "\n".join(f"[{i}] {t[:200]}" for i, t in enumerate(batch))

    client = _get_client()
    try:
        response = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Classify each numbered text chunk into one of: Facts, Rule, Analysis, Holding, Other.\n"
                        "Return a JSON array of strings, one per chunk. Example: [\"Facts\", \"Rule\", \"Analysis\"]"
                    ),
                },
                {"role": "user", "content": numbered},
            ],
            temperature=0.0,
            max_tokens=500,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        labels = json.loads(raw)
        if isinstance(labels, list):
            labels.extend(["Other"] * (len(chunks_text) - len(labels)))
            return labels[:len(chunks_text)]
    except Exception:
        pass

    return ["Other"] * len(chunks_text)


def chunk_document(text: str, metadata: LegalMetadata) -> list[ChunkModel]:
    """Split document text into legal-aware chunks with type classification."""
    paragraphs = _split_into_paragraphs(text)
    if not paragraphs:
        return []

    raw_chunks = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) > MAX_CHUNK_SIZE and current:
            raw_chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para

    if current and len(current) >= MIN_CHUNK_SIZE:
        raw_chunks.append(current)

    labels = [_classify_section(chunk) for chunk in raw_chunks]

    other_count = sum(1 for l in labels if l == "Other")
    if other_count > len(labels) * 0.6 and len(raw_chunks) > 0:
        llm_labels = _llm_classify_chunks(raw_chunks)
        for i, ll in enumerate(llm_labels):
            if i < len(labels) and labels[i] == "Other" and ll in ("Facts", "Rule", "Analysis", "Holding"):
                labels[i] = ll

    chunks = []
    for i, (text_chunk, label) in enumerate(zip(raw_chunks, labels)):
        chunks.append(
            ChunkModel(
                document_id=metadata.document_id,
                chunk_type=label,
                chunk_category=metadata.injury_class or "General",
                chunk_text=text_chunk.strip(),
                chunk_index=i,
            )
        )

    return chunks
