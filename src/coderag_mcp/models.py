from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceKind(StrEnum):
    COOKBOOK = "cookbook"
    DOCS = "docs"
    REPO = "repo"
    NOTEBOOK = "notebook"
    ARTICLE = "article"
    SNIPPET = "snippet"


class ChunkKind(StrEnum):
    DOC = "doc"
    CODE = "code"
    MIXED = "mixed"


class ConceptKind(StrEnum):
    DOMAIN = "domain"
    SUBDOMAIN = "subdomain"
    TOPIC = "topic"
    FRAMEWORK = "framework"
    API = "api"
    SYMBOL = "symbol"


class RelationType(StrEnum):
    HAS_CHUNK = "HAS_CHUNK"
    BELONGS_TO = "BELONGS_TO"
    HAS_TOPIC = "HAS_TOPIC"
    USES_API = "USES_API"
    IMPORTS_SYMBOL = "IMPORTS_SYMBOL"
    RELATED_TO = "RELATED_TO"
    PRECEDES = "PRECEDES"


class QueryIntent(StrEnum):
    GENERAL = "general"
    CODE = "code"
    CONCEPT = "concept"


ResponseMode = Literal["compact", "full"]


@dataclass(slots=True)
class SourceRecord:
    source_ref: str
    vendor: str
    framework: str
    language: str
    domain: str
    subdomain: str
    topics: list[str]
    source_kind: str
    title: str | None = None


@dataclass(slots=True)
class LoadedSource:
    metadata: SourceRecord
    source_url: str
    content: str
    content_type: str
    source_hash: str
    content_hash: str


@dataclass(slots=True)
class ChunkDraft:
    ordinal: int
    chunk_kind: str
    section_path: str
    summary: str
    content: str
    lexical_text: str
    symbols: list[str]
    imports: list[str]
    token_count: int
    title: str


@dataclass(slots=True)
class SearchCandidate:
    chunk_id: str
    document_id: str
    row: dict[str, Any]
    branch_scores: dict[str, float] = field(default_factory=dict)
    rerank_score: float = 0.0
    bonus_score: float = 0.0
    matched_concepts: list[str] = field(default_factory=list)
    related_chunk_ids: list[str] = field(default_factory=list)

    @property
    def final_score(self) -> float:
        return self.rerank_score + self.bonus_score


class SearchFilters(BaseModel):
    domain: str | None = None
    subdomain: str | None = None
    topics: list[str] = Field(default_factory=list)
    framework: str | None = None
    language: str | None = None
    vendor: str | None = None
    source_kind: str | None = None


class SearchHit(BaseModel):
    chunk_id: str
    document_id: str
    title: str
    source_url: str
    framework: str
    language: str
    domain: str
    subdomain: str
    topics: list[str] = Field(default_factory=list)
    excerpt: str
    score: float
    matched_concepts: list[str] = Field(default_factory=list)
    related_chunk_ids: list[str] = Field(default_factory=list)
    content: str | None = None


class CompactPassage(BaseModel):
    chunk_id: str
    section_path: str
    excerpt: str
    matched_concepts: list[str] = Field(default_factory=list)


class CompactSupportingPassage(BaseModel):
    chunk_id: str
    section_path: str


class CompactMatchReason(BaseModel):
    signals: list[str] = Field(default_factory=list)
    matched_concepts: list[str] = Field(default_factory=list)


class CompactSearchHit(BaseModel):
    document_id: str
    title: str
    source_url: str | None = None
    score: float
    best_passage: CompactPassage
    supporting_passages: list[CompactSupportingPassage] = Field(default_factory=list)
    why_matched: CompactMatchReason


SearchResult = CompactSearchHit | SearchHit


class ChunkView(BaseModel):
    chunk_id: str
    document_id: str
    title: str
    section_path: str
    chunk_kind: str
    summary: str
    content: str
    framework: str
    language: str
    domain: str
    subdomain: str
    topics: list[str] = Field(default_factory=list)
    symbols: list[str] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)
    sibling_chunk_ids: list[str] = Field(default_factory=list)
    related_chunk_ids: list[str] = Field(default_factory=list)


class DocumentView(BaseModel):
    document_id: str
    title: str
    source_url: str
    vendor: str
    framework: str
    language: str
    domain: str
    subdomain: str
    topics: list[str] = Field(default_factory=list)
    source_kind: str
    chunks: list[ChunkView] = Field(default_factory=list)
    related_concepts: list[str] = Field(default_factory=list)


class ConceptView(BaseModel):
    concept_id: str
    kind: str
    name: str
    slug: str
    parent_id: str | None = None
    aliases: list[str] = Field(default_factory=list)


class SearchExplanation(BaseModel):
    query: str
    intent: str
    filters: SearchFilters
    concept_hits: list[str] = Field(default_factory=list)
    hybrid_candidates: list[str] = Field(default_factory=list)
    code_candidates: list[str] = Field(default_factory=list)
    expanded_candidates: list[str] = Field(default_factory=list)
    reranked_candidates: list[str] = Field(default_factory=list)
    bonus_breakdown: dict[str, float] = Field(default_factory=dict)


class CatalogStats(BaseModel):
    documents: int
    chunks: int
    concepts: int
    relations: int


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobType(StrEnum):
    MANIFEST_INGEST = "manifest_ingest"
    URL_INGEST = "url_ingest"
    REBUILD_CATALOG = "rebuild_catalog"
    BUILD_RELATIONS = "build_relations"


class JobRecord(BaseModel):
    job_id: str
    job_type: str
    status: str = "pending"
    progress: float = 0.0
    items_total: int = 0
    items_processed: int = 0
    source_url: str | None = None
    manifest_path: str | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str


class JobView(BaseModel):
    job_id: str
    job_type: str
    status: str
    progress: float
    items_total: int
    items_processed: int
    source_url: str | None = None
    manifest_path: str | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str
    elapsed_seconds: float = 0.0


class CatalogRunResult(BaseModel):
    sources: int = 0
    documents: int = 0
    chunks: int = 0
    concepts: int = 0
    relations: int = 0
    errors: list[str] = Field(default_factory=list)
