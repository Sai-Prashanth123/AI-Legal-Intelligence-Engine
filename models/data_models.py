from pydantic import BaseModel, Field
from typing import Optional
from uuid import uuid4
from datetime import datetime


class DocumentModel(BaseModel):
    document_id: str = Field(default_factory=lambda: str(uuid4()))
    filename: str
    source: Optional[str] = None
    version: int = 1
    ingestion_date: Optional[datetime] = None
    file_path: Optional[str] = None
    page_count: Optional[int] = None
    ocr_confidence: Optional[float] = None
    status: str = "ingested"


class LegalMetadata(BaseModel):
    document_id: Optional[str] = None
    jurisdiction: Optional[str] = None
    court_level: Optional[str] = None
    case_year: Optional[int] = None
    injury_class: Optional[str] = None
    negligence_regime: Optional[str] = None
    statutes_cited: list[str] = Field(default_factory=list)
    settlement_amount: Optional[float] = None
    precedent_status: Optional[str] = None
    authority_score: Optional[float] = None
    fault_percentage: Optional[float] = None
    defense_patterns: list[str] = Field(default_factory=list)
    severity_score: Optional[float] = None


class ChunkModel(BaseModel):
    chunk_id: str = Field(default_factory=lambda: str(uuid4()))
    document_id: Optional[str] = None
    chunk_type: Optional[str] = None  # Facts, Rule, Analysis, Holding, Other
    chunk_category: Optional[str] = None
    chunk_text: str = ""
    chunk_index: int = 0
    page_number: Optional[int] = None


class CaseModel(BaseModel):
    case_id: str = Field(default_factory=lambda: str(uuid4()))
    filename: Optional[str] = None
    jurisdiction: Optional[str] = None
    injury_class: Optional[str] = None
    severity_score: Optional[float] = None
    negligence_type: Optional[str] = None
    fault_percentage: Optional[float] = None
    medical_total: Optional[float] = None
    wage_loss: Optional[float] = None
    policy_limit: Optional[float] = None
    defense_patterns: list[str] = Field(default_factory=list)
    raw_text: Optional[str] = None


class RetrievalResult(BaseModel):
    document_id: str
    chunk_id: Optional[str] = None
    chunk_text: str = ""
    score: float = 0.0
    jurisdiction: Optional[str] = None
    injury_class: Optional[str] = None
    court_level: Optional[str] = None
    case_year: Optional[int] = None
    authority_score: Optional[float] = None
    statutes_cited: list[str] = Field(default_factory=list)
    settlement_amount: Optional[float] = None


class RuleEngineResult(BaseModel):
    eligible: bool = True
    negligence_type: Optional[str] = None
    fault_percentage: Optional[float] = None
    fault_reduction: float = 1.0  # multiplier (e.g., 0.7 means 30% reduction)
    multiplier: float = 1.0
    statutory_cap: Optional[float] = None
    policy_cap: Optional[float] = None
    adjusted_damages: Optional[float] = None
    apportionment: dict = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class DamageEstimate(BaseModel):
    comparable_count: int = 0
    percentile_25: Optional[float] = None
    percentile_50: Optional[float] = None
    percentile_75: Optional[float] = None
    severity_adjusted: Optional[float] = None
    fault_adjusted: Optional[float] = None
    capped_amount: Optional[float] = None
    recommended_demand: Optional[float] = None
    confidence: float = 0.0


class ConflictReport(BaseModel):
    conflicts: list[dict] = Field(default_factory=list)
    hierarchy_resolution: Optional[str] = None
    confidence: float = 1.0
    majority_position: Optional[str] = None
    minority_positions: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class DemandDraft(BaseModel):
    draft_id: str = Field(default_factory=lambda: str(uuid4()))
    case_id: Optional[str] = None
    draft_content: str = ""
    demand_amount: Optional[float] = None
    confidence_score: float = 0.0
    precedents_used: list[str] = Field(default_factory=list)
    statutes_cited: list[str] = Field(default_factory=list)
    conflicts_found: Optional[str] = None
    created_at: Optional[datetime] = None
