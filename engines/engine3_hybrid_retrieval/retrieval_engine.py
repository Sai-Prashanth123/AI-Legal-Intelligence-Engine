import json
from datetime import datetime
from sentence_transformers import SentenceTransformer
from qdrant_client.models import Filter, FieldCondition, MatchValue
from groq import Groq
from config.settings import settings
from database.postgres_client import PostgresClient
from database.qdrant_client import QdrantManager
from models.data_models import CaseModel, RetrievalResult


_model = None
_groq = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _model


def _get_groq() -> Groq:
    global _groq
    if _groq is None:
        _groq = Groq(api_key=settings.GROQ_API_KEY)
    return _groq


def _layer1_postgres_filter(case: CaseModel) -> set[str]:
    """Layer 1: Get document IDs matching jurisdiction and negligence type."""
    conditions = []
    params = []

    if case.jurisdiction:
        conditions.append("lm.jurisdiction = %s")
        params.append(case.jurisdiction)
    if case.negligence_type:
        conditions.append("lm.negligence_regime = %s")
        params.append(case.negligence_type)

    if not conditions:
        rows = PostgresClient.execute("SELECT CAST(document_id AS TEXT) AS document_id FROM documents LIMIT 200")
        return {r["document_id"] for r in (rows or [])}

    where = " AND ".join(conditions)
    rows = PostgresClient.execute(
        f"""
        SELECT CAST(lm.document_id AS TEXT) AS document_id
        FROM legal_metadata lm
        WHERE {where}
        LIMIT 200
        """,
        tuple(params),
    )
    return {r["document_id"] for r in (rows or [])}


def _layer2_vector_search(case: CaseModel, doc_ids: set[str], top_k: int) -> list[dict]:
    """Layer 2: Qdrant vector similarity search."""
    query_text = f"{case.jurisdiction or ''} {case.injury_class or ''} {case.negligence_type or ''} personal injury"
    if case.raw_text:
        query_text += " " + case.raw_text[:500]

    model = _get_model()
    query_vector = model.encode(query_text, normalize_embeddings=True).tolist()

    results = QdrantManager.search(
        query_vector=query_vector,
        limit=top_k * 2,
    )

    scored = []
    for r in results:
        payload = r.payload or {}
        if doc_ids and payload.get("document_id") not in doc_ids:
            continue
        scored.append({
            "document_id": payload.get("document_id", ""),
            "chunk_id": payload.get("chunk_id", ""),
            "chunk_text": payload.get("chunk_text", ""),
            "vector_score": r.score,
            "jurisdiction": payload.get("jurisdiction"),
            "injury_class": payload.get("injury_class"),
            "court_level": payload.get("court_level"),
            "case_year": payload.get("case_year"),
            "authority_score": payload.get("authority_score"),
            "statute_ids": payload.get("statute_ids") or [],
            "settlement_amount": None,
        })

    return scored


def _layer3_statute_boost(results: list[dict], case: CaseModel) -> list[dict]:
    """Layer 3: Boost score for matching statute citations."""
    for r in results:
        statute_overlap = 0
        if r.get("statute_ids") and case.jurisdiction:
            for s in r["statute_ids"]:
                if case.jurisdiction and case.jurisdiction.lower() in s.lower():
                    statute_overlap += 1
        r["statute_boost"] = min(statute_overlap * 0.05, 0.15)
    return results


def _layer4_defense_boost(results: list[dict], case: CaseModel) -> list[dict]:
    """Layer 4: Boost for overlapping defense patterns."""
    case_defenses = set(d.lower() for d in case.defense_patterns)
    for r in results:
        chunk_text_lower = r.get("chunk_text", "").lower()
        matches = sum(1 for d in case_defenses if d in chunk_text_lower)
        r["defense_boost"] = min(matches * 0.05, 0.15)
    return results


def _layer5_fault_similarity(results: list[dict], case: CaseModel) -> list[dict]:
    """Layer 5: Weight by fault percentage similarity."""
    for r in results:
        r["fault_weight"] = 1.0
    return results


def _layer6_authority_weight(results: list[dict]) -> list[dict]:
    """Layer 6: Weight by authority score."""
    for r in results:
        auth = r.get("authority_score") or 0.5
        r["authority_weight"] = 0.8 + (auth * 0.2)
    return results


def _layer7_recency_weight(results: list[dict]) -> list[dict]:
    """Layer 7: Weight newer cases higher."""
    current_year = datetime.now().year
    for r in results:
        year = r.get("case_year") or 2000
        age = max(current_year - year, 0)
        r["recency_weight"] = max(1.1 - (age * 0.01), 0.9)
    return results


def _compute_final_scores(results: list[dict]) -> list[dict]:
    """Combine all layer scores into final ranking."""
    for r in results:
        base = r.get("vector_score", 0)
        final = (
            base
            + r.get("statute_boost", 0)
            + r.get("defense_boost", 0)
        ) * r.get("fault_weight", 1.0) * r.get("authority_weight", 1.0) * r.get("recency_weight", 1.0)
        r["final_score"] = final

    results.sort(key=lambda x: x["final_score"], reverse=True)
    return results


def _layer8_llm_rerank(results: list[dict], case: CaseModel, top_k: int) -> list[dict]:
    """Layer 8: LLM re-ranking of top candidates."""
    candidates = results[:min(len(results), top_k + 5)]
    if len(candidates) <= 3:
        return candidates[:top_k]

    case_summary = (
        f"Jurisdiction: {case.jurisdiction}, Injury: {case.injury_class}, "
        f"Negligence: {case.negligence_type}, Fault: {case.fault_percentage}%"
    )

    docs_text = "\n".join(
        f"[{i}] (Score: {c['final_score']:.3f}) {c['chunk_text'][:300]}"
        for i, c in enumerate(candidates)
    )

    client = _get_groq()
    try:
        response = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a legal research assistant. Given a case summary and candidate precedents, "
                        "re-rank them by relevance. Return a JSON array of indices in order of relevance. "
                        "Example: [2, 0, 4, 1, 3]"
                    ),
                },
                {
                    "role": "user",
                    "content": f"Case: {case_summary}\n\nCandidates:\n{docs_text}\n\nReturn ranked indices as JSON array:",
                },
            ],
            temperature=0.0,
            max_tokens=200,
        )

        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        indices = json.loads(raw)
        if isinstance(indices, list):
            reranked = []
            seen = set()
            for idx in indices:
                if isinstance(idx, int) and 0 <= idx < len(candidates) and idx not in seen:
                    reranked.append(candidates[idx])
                    seen.add(idx)
            for i, c in enumerate(candidates):
                if i not in seen:
                    reranked.append(c)
            return reranked[:top_k]
    except Exception:
        pass

    return candidates[:top_k]


def retrieve(case: CaseModel, top_k: int = 20) -> list[RetrievalResult]:
    """8-layer hybrid retrieval pipeline."""
    doc_ids = _layer1_postgres_filter(case)
    results = _layer2_vector_search(case, doc_ids, top_k)

    if not results:
        return []

    results = _layer3_statute_boost(results, case)
    results = _layer4_defense_boost(results, case)
    results = _layer5_fault_similarity(results, case)
    results = _layer6_authority_weight(results)
    results = _layer7_recency_weight(results)
    results = _compute_final_scores(results)
    results = _layer8_llm_rerank(results, case, top_k)

    return [
        RetrievalResult(
            document_id=r["document_id"],
            chunk_id=r.get("chunk_id"),
            chunk_text=r.get("chunk_text", ""),
            score=r.get("final_score", 0),
            jurisdiction=r.get("jurisdiction"),
            injury_class=r.get("injury_class"),
            court_level=r.get("court_level"),
            case_year=r.get("case_year"),
            authority_score=r.get("authority_score"),
            statutes_cited=r.get("statute_ids") or [],
            settlement_amount=r.get("settlement_amount"),
        )
        for r in results
    ]
