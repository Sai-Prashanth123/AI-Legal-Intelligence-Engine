from qdrant_client.models import PointStruct
from database.postgres_client import PostgresClient
from database.qdrant_client import QdrantManager
from database.neo4j_client import Neo4jClient
from models.data_models import DocumentModel, LegalMetadata, ChunkModel


def store_document(
    doc: DocumentModel,
    metadata: LegalMetadata,
    chunks: list[ChunkModel],
    embeddings: list[dict],
):
    """Store document data across all 3 databases."""
    _store_postgres(doc, metadata, chunks)
    _store_qdrant(embeddings)
    _store_neo4j(doc, metadata)


def _store_postgres(
    doc: DocumentModel, metadata: LegalMetadata, chunks: list[ChunkModel]
):
    PostgresClient.execute(
        """
        INSERT INTO documents (document_id, filename, source, version, file_path, page_count, ocr_confidence, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (document_id) DO NOTHING
        """,
        (
            doc.document_id, doc.filename, doc.source, doc.version,
            doc.file_path, doc.page_count, doc.ocr_confidence, doc.status,
        ),
    )

    PostgresClient.execute(
        """
        INSERT INTO legal_metadata (
            document_id, jurisdiction, court_level, case_year, injury_class,
            negligence_regime, statutes_cited, settlement_amount, precedent_status,
            authority_score, fault_percentage, defense_patterns, severity_score
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            doc.document_id, metadata.jurisdiction, metadata.court_level,
            metadata.case_year, metadata.injury_class, metadata.negligence_regime,
            metadata.statutes_cited, metadata.settlement_amount,
            metadata.precedent_status, metadata.authority_score,
            metadata.fault_percentage, metadata.defense_patterns,
            metadata.severity_score,
        ),
    )

    for chunk in chunks:
        PostgresClient.execute(
            """
            INSERT INTO chunks (chunk_id, document_id, chunk_type, chunk_category, chunk_text, chunk_index, page_number)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (chunk_id) DO NOTHING
            """,
            (
                chunk.chunk_id, chunk.document_id, chunk.chunk_type,
                chunk.chunk_category, chunk.chunk_text, chunk.chunk_index,
                chunk.page_number,
            ),
        )


def _store_qdrant(embeddings: list[dict]):
    points = [
        PointStruct(
            id=emb["id"],
            vector=emb["vector"],
            payload=emb["payload"],
        )
        for emb in embeddings
    ]
    if points:
        QdrantManager.upsert_vectors(points)


def _store_neo4j(doc: DocumentModel, metadata: LegalMetadata):
    Neo4jClient.create_document_node(
        document_id=doc.document_id,
        title=doc.filename,
        jurisdiction=metadata.jurisdiction or "",
        court_level=metadata.court_level or "",
        year=metadata.case_year or 0,
        authority_score=metadata.authority_score or 0.0,
    )

    for statute in metadata.statutes_cited:
        Neo4jClient.create_statute_node(
            statute_id=statute,
            title=statute,
            jurisdiction=metadata.jurisdiction or "",
        )
        Neo4jClient.create_cites_relationship(
            document_id=doc.document_id,
            statute_id=statute,
        )
