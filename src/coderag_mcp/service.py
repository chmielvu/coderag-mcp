from __future__ import annotations

from .catalog import CatalogBuilder
from .config import Settings
from .embeddings import EmbeddingProvider, build_embedder
from .evaluation import EvalSummary, RagEvaluator
from .inspection import CatalogInspector
from .models import ChunkView, DocumentView, ResponseMode, SearchExplanation, SearchFilters, SearchResult
from .rerankers import Reranker, build_reranker
from .retrieval import Retriever
from .store import LanceCatalogStore
from .taxonomy import browse


class CodeRAGService:
    def __init__(
        self,
        settings: Settings,
        embedder: EmbeddingProvider | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        self.settings = settings
        self.embedder = embedder or build_embedder(settings)
        self.reranker = reranker or build_reranker(settings)
        self.store = LanceCatalogStore(settings)
        self.inspector = CatalogInspector(self.store)
        self.catalog = CatalogBuilder(self.store, self.embedder, settings)
        self.retriever = Retriever(
            self.store,
            self.embedder,
            self.reranker,
            settings.hybrid_limit,
            settings.code_limit,
            settings.relation_limit,
            settings.rerank_limit,
        )
        self.evaluator = RagEvaluator(self.retriever, settings.top_k)

    def self_check(self) -> None:
        self.store.ensure_runtime_ready()
        self.embedder.healthcheck()
        self.reranker.healthcheck()

    def rebuild_catalog(self, manifest_path_or_url: str):
        return self.catalog.rebuild_from_manifest(manifest_path_or_url)

    def ingest_sources(self, manifest_path_or_url: str):
        return self.catalog.ingest_manifest(manifest_path_or_url)

    def build_relations(self):
        self.catalog.rebuild_relations()
        return self.store.stats()

    def search_examples(
        self,
        query: str,
        filters: SearchFilters | None = None,
        limit: int | None = None,
        mode: ResponseMode = "compact",
        include_related: bool = False,
    ) -> tuple[list[SearchResult], SearchExplanation]:
        return self.retriever.search(query, filters or SearchFilters(), limit or self.settings.top_k, mode, include_related)

    def get_chunk(self, chunk_id: str, include_document: bool = True, include_neighbors: bool = True, include_relations: bool = True) -> dict | None:
        row = self.store.get_chunk(chunk_id)
        if row is None:
            return None
        sibling_ids = []
        if include_neighbors:
            sibling_ids = [chunk["chunk_id"] for chunk in self.store.get_document_chunks(row["document_id"]) if chunk["chunk_id"] != chunk_id]
        related_ids = self.retriever._related_chunk_ids(chunk_id) if include_relations else []
        payload = ChunkView(
            chunk_id=row["chunk_id"],
            document_id=row["document_id"],
            title=row["title"],
            section_path=row["section_path"],
            chunk_kind=row["chunk_kind"],
            summary=row["summary"],
            content=row["content"],
            framework=row["framework"],
            language=row["language"],
            domain=row["domain"],
            subdomain=row["subdomain"],
            topics=row.get("topics", []),
            symbols=row.get("symbols", []),
            imports=row.get("imports", []),
            sibling_chunk_ids=sibling_ids,
            related_chunk_ids=related_ids,
        ).model_dump()
        if include_document:
            payload["document"] = self.get_document(row["document_id"], include_chunks=False, include_relations=include_relations)
        return payload

    def get_document(self, document_id: str, include_chunks: bool = False, include_relations: bool = True) -> dict | None:
        row = self.store.get_document(document_id)
        if row is None:
            return None
        chunks = [self.get_chunk(chunk["chunk_id"], include_document=False, include_neighbors=False, include_relations=False) for chunk in self.store.get_document_chunks(document_id)] if include_chunks else []
        relations = self.store.get_document_relations(document_id) if include_relations else []
        return DocumentView(
            document_id=row["document_id"],
            title=row["title"],
            source_url=row["source_url"],
            vendor=row["vendor"],
            framework=row["framework"],
            language=row["language"],
            domain=row["domain"],
            subdomain=row["subdomain"],
            topics=row.get("topics", []),
            source_kind=row["source_kind"],
            chunks=[ChunkView.model_validate(chunk) for chunk in chunks if chunk],
            related_concepts=sorted({relation["to_id"] for relation in relations if relation["to_type"] == "concept"}),
        ).model_dump()

    def browse_taxonomy(self, domain: str | None = None, subdomain: str | None = None, topic: str | None = None) -> list[dict]:
        return browse(domain=domain, subdomain=subdomain, topic=topic)

    def explain_search(self, query: str, filters: SearchFilters | None = None, limit: int | None = None) -> dict:
        _, explanation = self.search_examples(query, filters=filters, limit=limit)
        return explanation.model_dump()

    def run_eval(self, dataset_path: str | None = None) -> EvalSummary:
        return self.evaluator.run(dataset_path or self.settings.default_eval_path)

    def stats(self):
        return self.store.stats()

    def inspect_schema(self, table_name: str | None = None) -> dict[str, object]:
        return self.inspector.schema_summary(table_name)

    def inspect_table(self, table_name: str, limit: int = 20) -> dict[str, object]:
        return self.inspector.inspect_table(table_name, limit)

    def inspect_relations(self, target_id: str, limit: int = 50) -> dict[str, object]:
        return self.inspector.inspect_relations(target_id, limit)
