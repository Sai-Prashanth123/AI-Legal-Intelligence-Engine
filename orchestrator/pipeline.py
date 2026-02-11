"""End-to-end orchestrator that chains all engines together."""

import shutil
from pathlib import Path
from config.settings import settings
from database.schema import create_tables
from models.data_models import DocumentModel, LegalMetadata, CaseModel, DemandDraft

from engines.engine1_document_intelligence.ocr_extractor import extract_text
from engines.engine1_document_intelligence.legal_extractor import extract_metadata
from engines.engine1_document_intelligence.smart_chunker import chunk_document
from engines.engine1_document_intelligence.embedding_enricher import generate_embeddings
from engines.engine1_document_intelligence.storage_manager import store_document
from engines.engine1_document_intelligence.guardrails import check_duplicate, validate_metadata
from engines.engine1_document_intelligence.quality_enhancer import enhance_metadata

from engines.engine2_case_extraction.case_extractor import extract_case
from engines.engine3_hybrid_retrieval.retrieval_engine import retrieve
from engines.engine4_rule_engine.rule_engine import apply_rules
from engines.engine5_damage_estimation.damage_engine import estimate_damages
from engines.engine6_conflict_resolution.conflict_engine import detect_conflicts
from engines.engine7_draft_generation.draft_engine import generate_draft


def _ensure_tables():
    """Ensure PostgreSQL tables exist."""
    try:
        create_tables()
    except Exception:
        pass  # Tables may already exist


def ingest_document(pdf_path: str, source: str = None) -> dict:
    """Run the full Engine 1 document intelligence pipeline.

    Returns dict with: document, metadata, chunks_count, status, errors
    """
    _ensure_tables()

    filename = Path(pdf_path).name
    result = {
        "document": None,
        "metadata": None,
        "chunks_count": 0,
        "status": "pending",
        "errors": [],
    }

    # Stage 0: Duplicate check
    if check_duplicate(filename):
        result["status"] = "duplicate"
        result["errors"].append(f"Document '{filename}' already exists")
        return result

    # Stage 1: Text extraction
    try:
        text, page_count, confidence = extract_text(pdf_path)
        if not text.strip():
            result["status"] = "failed"
            result["errors"].append("No text extracted from PDF")
            return result
    except Exception as e:
        result["status"] = "failed"
        result["errors"].append(f"OCR failed: {str(e)}")
        return result

    # Create document model
    doc = DocumentModel(
        filename=filename,
        source=source or filename,
        file_path=pdf_path,
        page_count=page_count,
        ocr_confidence=confidence,
    )

    # Stage 2: Legal metadata extraction
    try:
        metadata = extract_metadata(text)
        metadata.document_id = doc.document_id
    except Exception as e:
        result["errors"].append(f"Metadata extraction failed: {str(e)}")
        metadata = LegalMetadata(document_id=doc.document_id)

    # Stage 6: Validate metadata
    valid, validation_errors = validate_metadata(metadata)
    if not valid:
        result["errors"].extend(validation_errors)

    # Stage 7: Quality enhancement
    metadata = enhance_metadata(metadata, text)

    # Stage 3: Smart chunking
    try:
        chunks = chunk_document(text, metadata)
    except Exception as e:
        result["errors"].append(f"Chunking failed: {str(e)}")
        chunks = []

    # Stage 4: Embedding generation
    try:
        embeddings = generate_embeddings(chunks, metadata)
    except Exception as e:
        result["errors"].append(f"Embedding generation failed: {str(e)}")
        embeddings = []

    # Stage 5: Store to all 3 databases
    try:
        store_document(doc, metadata, chunks, embeddings)
        doc.status = "ingested"
    except Exception as e:
        result["errors"].append(f"Storage failed: {str(e)}")
        doc.status = "failed"

    # Copy file to legal_documents storage
    try:
        dest = Path(settings.LEGAL_DOCS_PATH) / filename
        if not dest.exists():
            shutil.copy2(pdf_path, dest)
    except Exception:
        pass

    result["document"] = doc
    result["metadata"] = metadata
    result["chunks_count"] = len(chunks)
    result["status"] = doc.status

    return result


def analyze_case(pdf_path: str) -> dict:
    """Run the full case analysis pipeline (Engines 2-7).

    Returns dict with: case, retrieved, rule_result, damages, conflicts, draft, errors
    """
    _ensure_tables()

    result = {
        "case": None,
        "retrieved": [],
        "rule_result": None,
        "damages": None,
        "conflicts": None,
        "draft": None,
        "errors": [],
    }

    # Engine 2: Case extraction
    try:
        case = extract_case(pdf_path)
        result["case"] = case
    except Exception as e:
        result["errors"].append(f"Case extraction failed: {str(e)}")
        return result

    # Copy file to case_files storage
    try:
        dest = Path(settings.CASE_FILES_PATH) / Path(pdf_path).name
        if not dest.exists():
            shutil.copy2(pdf_path, dest)
    except Exception:
        pass

    # Engine 3: Hybrid retrieval
    try:
        retrieved = retrieve(case, top_k=20)
        result["retrieved"] = retrieved
    except Exception as e:
        result["errors"].append(f"Retrieval failed: {str(e)}")
        retrieved = []

    # Engine 4: Rule engine
    try:
        rule_result = apply_rules(case)
        result["rule_result"] = rule_result
    except Exception as e:
        result["errors"].append(f"Rule engine failed: {str(e)}")
        from models.data_models import RuleEngineResult
        rule_result = RuleEngineResult()

    # Engine 5: Damage estimation
    try:
        damages = estimate_damages(case, rule_result)
        result["damages"] = damages
    except Exception as e:
        result["errors"].append(f"Damage estimation failed: {str(e)}")
        from models.data_models import DamageEstimate
        damages = DamageEstimate()

    # Engine 6: Conflict resolution
    try:
        conflicts = detect_conflicts(case, retrieved)
        result["conflicts"] = conflicts
    except Exception as e:
        result["errors"].append(f"Conflict resolution failed: {str(e)}")
        from models.data_models import ConflictReport
        conflicts = ConflictReport()

    # Engine 7: Draft generation
    try:
        draft = generate_draft(case, retrieved, rule_result, damages, conflicts)
        result["draft"] = draft
    except Exception as e:
        result["errors"].append(f"Draft generation failed: {str(e)}")

    return result
