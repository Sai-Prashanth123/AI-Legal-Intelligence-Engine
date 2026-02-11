from sentence_transformers import SentenceTransformer
from config.settings import settings
from models.data_models import ChunkModel, LegalMetadata


_model = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _model


def _build_enriched_text(chunk: ChunkModel, metadata: LegalMetadata) -> str:
    prefix_parts = []
    if metadata.jurisdiction:
        prefix_parts.append(f"Jurisdiction: {metadata.jurisdiction}")
    if metadata.injury_class:
        prefix_parts.append(f"Injury: {metadata.injury_class}")
    if metadata.negligence_regime:
        prefix_parts.append(f"Negligence: {metadata.negligence_regime}")
    if chunk.chunk_type:
        prefix_parts.append(f"Section: {chunk.chunk_type}")

    prefix = " | ".join(prefix_parts)
    return f"{prefix}\n{chunk.chunk_text}" if prefix else chunk.chunk_text


def generate_embeddings(
    chunks: list[ChunkModel], metadata: LegalMetadata
) -> list[dict]:
    """Generate embeddings for chunks with metadata enrichment."""
    if not chunks:
        return []

    model = _get_model()
    texts = [_build_enriched_text(c, metadata) for c in chunks]
    vectors = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)

    results = []
    for chunk, vector in zip(chunks, vectors):
        payload = {
            "document_id": chunk.document_id,
            "chunk_id": chunk.chunk_id,
            "chunk_type": chunk.chunk_type,
            "chunk_category": chunk.chunk_category,
            "chunk_text": chunk.chunk_text,
            "jurisdiction": metadata.jurisdiction,
            "injury_class": metadata.injury_class,
            "negligence_regime": metadata.negligence_regime,
            "court_level": metadata.court_level,
            "case_year": metadata.case_year,
            "authority_score": metadata.authority_score,
            "severity_score": metadata.severity_score,
            "statute_ids": metadata.statutes_cited,
        }
        results.append({
            "id": chunk.chunk_id,
            "vector": vector.tolist(),
            "payload": payload,
        })

    return results
