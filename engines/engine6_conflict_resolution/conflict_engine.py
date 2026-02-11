"""Conflict Detection & Resolution Engine."""

from database.neo4j_client import Neo4jClient
from database.postgres_client import PostgresClient
from models.data_models import CaseModel, RetrievalResult, ConflictReport


COURT_HIERARCHY = {
    "Supreme Court": 5,
    "Federal Circuit": 4,
    "Appellate": 3,
    "Federal District": 2,
    "Trial Court": 1,
}


def _get_document_metadata(document_ids: list[str]) -> dict[str, dict]:
    if not document_ids:
        return {}
    placeholders = ",".join(["%s"] * len(document_ids))
    rows = PostgresClient.execute(
        f"""
        SELECT CAST(lm.document_id AS TEXT) AS document_id,
               lm.jurisdiction, lm.court_level, lm.case_year,
               lm.precedent_status, lm.authority_score
        FROM legal_metadata lm
        WHERE CAST(lm.document_id AS TEXT) IN ({placeholders})
        """,
        tuple(document_ids),
    )
    return {r["document_id"]: dict(r) for r in (rows or [])}


def _find_graph_conflicts(document_ids: list[str]) -> list[dict]:
    if not document_ids:
        return []
    conflicts = []
    for doc_id in document_ids:
        try:
            graph_results = Neo4jClient.find_conflicts(doc_id)
            for record in graph_results:
                if record.get("conflicts") or record.get("overruled_by"):
                    conflicts.append({
                        "document_id": doc_id,
                        "statute": record.get("statute"),
                        "conflicting_docs": record.get("conflicts") or [],
                        "overruled_by": record.get("overruled_by") or [],
                        "citing_docs": record.get("citing_docs") or [],
                    })
        except Exception:
            continue
    return conflicts


def _resolve_by_hierarchy(conflicts: list[dict], doc_metadata: dict[str, dict]) -> str:
    if not conflicts:
        return "No conflicts detected"
    resolutions = []
    for conflict in conflicts:
        doc_id = conflict["document_id"]
        doc_meta = doc_metadata.get(doc_id, {})
        doc_level = doc_meta.get("court_level", "Trial Court")
        doc_rank = COURT_HIERARCHY.get(doc_level, 1)

        for overruler_id in conflict.get("overruled_by", []):
            overruler_meta = doc_metadata.get(overruler_id, {})
            overruler_level = overruler_meta.get("court_level", "Trial Court")
            overruler_rank = COURT_HIERARCHY.get(overruler_level, 1)
            if overruler_rank >= doc_rank:
                resolutions.append(
                    f"Document {doc_id[:8]}... ({doc_level}) overruled by "
                    f"{overruler_id[:8]}... ({overruler_level})"
                )

        for conf_id in conflict.get("conflicting_docs", []):
            conf_meta = doc_metadata.get(conf_id, {})
            conf_level = conf_meta.get("court_level", "Trial Court")
            conf_rank = COURT_HIERARCHY.get(conf_level, 1)
            if conf_rank > doc_rank:
                resolutions.append(
                    f"Conflict: prefer {conf_id[:8]}... ({conf_level}) over {doc_id[:8]}... ({doc_level})"
                )
            elif conf_rank == doc_rank:
                doc_year = doc_meta.get("case_year", 0)
                conf_year = conf_meta.get("case_year", 0)
                if conf_year > doc_year:
                    resolutions.append(
                        f"Same-level conflict: prefer newer {conf_id[:8]}... ({conf_year})"
                    )

    return "; ".join(resolutions) if resolutions else "Conflicts detected but no clear hierarchy resolution"


def _determine_positions(conflicts: list[dict], doc_metadata: dict[str, dict]) -> tuple[str, list[str]]:
    if not conflicts:
        return "No conflicting positions", []
    doc_citation_counts = {}
    for conflict in conflicts:
        doc_id = conflict["document_id"]
        doc_citation_counts[doc_id] = len(conflict.get("citing_docs", []))

    if not doc_citation_counts:
        return "Insufficient data to determine majority", []

    sorted_docs = sorted(doc_citation_counts.items(), key=lambda x: x[1], reverse=True)
    majority_doc = sorted_docs[0][0]
    majority_meta = doc_metadata.get(majority_doc, {})
    majority = f"Majority: {majority_doc[:8]}... ({majority_meta.get('court_level', 'Unknown')}, {majority_meta.get('case_year', '?')})"

    minority = []
    for doc_id, count in sorted_docs[1:]:
        meta = doc_metadata.get(doc_id, {})
        minority.append(f"Minority: {doc_id[:8]}... ({meta.get('court_level', 'Unknown')}, {meta.get('case_year', '?')})")

    return majority, minority


def detect_conflicts(case: CaseModel, retrieved_docs: list[RetrievalResult]) -> ConflictReport:
    """Detect and resolve conflicts among retrieved precedents."""
    doc_ids = list(set(r.document_id for r in retrieved_docs if r.document_id))

    if not doc_ids:
        return ConflictReport(confidence=1.0, hierarchy_resolution="No documents to analyze")

    doc_metadata = _get_document_metadata(doc_ids)
    graph_conflicts = _find_graph_conflicts(doc_ids)

    if not graph_conflicts:
        return ConflictReport(
            confidence=1.0,
            hierarchy_resolution="No conflicts found among retrieved precedents",
            notes=["All retrieved precedents are consistent"],
        )

    resolution = _resolve_by_hierarchy(graph_conflicts, doc_metadata)
    majority, minority = _determine_positions(graph_conflicts, doc_metadata)
    confidence = max(1.0 - (len(graph_conflicts) * 0.15), 0.3)

    return ConflictReport(
        conflicts=graph_conflicts,
        hierarchy_resolution=resolution,
        confidence=round(confidence, 2),
        majority_position=majority,
        minority_positions=minority,
        notes=[
            f"Found {len(graph_conflicts)} potential conflicts",
            f"Analyzed {len(doc_ids)} unique documents",
        ],
    )
