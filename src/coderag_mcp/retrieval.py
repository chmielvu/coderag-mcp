from __future__ import annotations

from collections import defaultdict

from .embeddings import EmbeddingProvider
from .models import (
    CompactMatchReason,
    CompactPassage,
    CompactSearchHit,
    CompactSupportingPassage,
    QueryIntent,
    ResponseMode,
    SearchCandidate,
    SearchExplanation,
    SearchFilters,
    SearchHit,
    SearchResult,
)
from .rerankers import Reranker
from .store import LanceCatalogStore
from .utils import short_excerpt, slugify, tokenize


class Retriever:
    def __init__(
        self,
        store: LanceCatalogStore,
        embedder: EmbeddingProvider,
        reranker: Reranker,
        hybrid_limit: int,
        code_limit: int,
        relation_limit: int,
        rerank_limit: int,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.reranker = reranker
        self.hybrid_limit = hybrid_limit
        self.code_limit = code_limit
        self.relation_limit = relation_limit
        self.rerank_limit = rerank_limit

    def search(
        self,
        query: str,
        filters: SearchFilters,
        limit: int,
        mode: ResponseMode,
        include_related: bool,
    ) -> tuple[list[SearchResult], SearchExplanation]:
        intent = classify_query(query)
        query_vector = self.embedder.embed_query(query)
        concept_hits = self.store.search_concepts(query)
        candidates: dict[str, SearchCandidate] = {}

        hybrid_rows = self.store.search_hybrid(query, query_vector, filters, self.hybrid_limit)
        _accumulate(candidates, hybrid_rows, "hybrid")
        code_rows = self.store.search_code(query_vector, filters, self.code_limit) if intent == QueryIntent.CODE else []
        _accumulate(candidates, code_rows, "code")

        expanded_ids = self._expand_candidates(candidates, concept_hits)
        expanded_rows = self.store.get_chunks_by_ids(expanded_ids[: self.relation_limit])
        _accumulate(candidates, expanded_rows, "relation")

        ordered = list(candidates.values())
        rerank_inputs = [self._rerank_document(candidate.row) for candidate in ordered[: self.rerank_limit]]
        rerank_scores = self.reranker.score(query, rerank_inputs)
        for candidate, score in zip(ordered[: self.rerank_limit], rerank_scores, strict=True):
            candidate.rerank_score = score
            candidate.matched_concepts = self._matched_concepts(query, candidate.row, concept_hits)
            candidate.related_chunk_ids = self._related_chunk_ids(candidate.row["chunk_id"]) if include_related else []
            candidate.bonus_score = self._bonus_score(candidate.row, candidate.matched_concepts)
        ordered.sort(key=lambda candidate: candidate.final_score, reverse=True)

        explanation = SearchExplanation(
            query=query,
            intent=intent.value,
            filters=filters,
            concept_hits=[row["concept_id"] for row in concept_hits],
            hybrid_candidates=[row["chunk_id"] for row in hybrid_rows],
            code_candidates=[row["chunk_id"] for row in code_rows],
            expanded_candidates=expanded_ids,
            reranked_candidates=[candidate.chunk_id for candidate in ordered[:limit]],
            bonus_breakdown={"matched_concept": 0.03},
        )
        if mode == "compact":
            return self._to_compact_hits(ordered, limit), explanation
        return [self._to_hit(candidate) for candidate in ordered[:limit]], explanation

    def _expand_candidates(self, candidates: dict[str, SearchCandidate], concept_hits: list[dict]) -> list[str]:
        initial_ids = list(candidates)
        relations = self.store.get_relations_for_targets(initial_ids + [row["concept_id"] for row in concept_hits])
        related_ids: list[str] = []
        for relation in relations:
            for candidate_id in (relation["from_id"], relation["to_id"]):
                if candidate_id in candidates:
                    continue
                if relation["from_type"] == "chunk" and relation["from_id"] == candidate_id:
                    related_ids.append(candidate_id)
                if relation["to_type"] == "chunk" and relation["to_id"] == candidate_id:
                    related_ids.append(candidate_id)
        by_document: dict[str, list[dict]] = defaultdict(list)
        for row in self.store.get_chunks_by_ids(initial_ids):
            by_document[row["document_id"]].append(row)
        for document_id in by_document:
            document_chunks = self.store.get_document_chunks(document_id)
            anchor_ordinals = {row["ordinal"] for row in by_document[document_id]}
            for row in document_chunks:
                if any(abs(row["ordinal"] - ordinal) == 1 for ordinal in anchor_ordinals):
                    related_ids.append(row["chunk_id"])
        return _dedupe(related_ids)

    def _matched_concepts(self, query: str, row: dict, concept_hits: list[dict]) -> list[str]:
        matched = []
        query_terms = set(tokenize(query))
        topic_terms = {slugify(topic) for topic in row.get("topics", [])}
        if query_terms.intersection(topic_terms):
            matched.extend(sorted(topic_terms.intersection(query_terms)))
        matched.extend(row["concept_id"] for row in concept_hits if row["slug"] in topic_terms)
        return _dedupe(matched)

    def _related_chunk_ids(self, chunk_id: str) -> list[str]:
        relations = self.store.get_relations_for_targets([chunk_id])
        result: list[str] = []
        for relation in relations:
            if relation["from_type"] == "chunk" and relation["from_id"] != chunk_id:
                result.append(relation["from_id"])
            if relation["to_type"] == "chunk" and relation["to_id"] != chunk_id:
                result.append(relation["to_id"])
        return _dedupe(result)

    @staticmethod
    def _bonus_score(row: dict, matched_concepts: list[str]) -> float:
        bonus = 0.0
        if matched_concepts:
            bonus += 0.03
        return bonus

    @staticmethod
    def _rerank_document(row: dict) -> str:
        return "\n".join(
            [
                row["title"],
                f"{row['framework']} {row['language']} {row['domain']} {row['subdomain']}",
                f"topics: {', '.join(row.get('topics', []))}",
                row["summary"],
                row["content"][:2500],
            ]
        )

    @staticmethod
    def _to_hit(candidate: SearchCandidate) -> SearchHit:
        return SearchHit(
            chunk_id=candidate.chunk_id,
            document_id=candidate.document_id,
            title=candidate.row["title"],
            source_url=candidate.row["source_url"],
            framework=candidate.row["framework"],
            language=candidate.row["language"],
            domain=candidate.row["domain"],
            subdomain=candidate.row["subdomain"],
            topics=candidate.row.get("topics", []),
            excerpt=short_excerpt(candidate.row["content"]),
            score=round(candidate.final_score, 6),
            matched_concepts=candidate.matched_concepts,
            related_chunk_ids=candidate.related_chunk_ids,
            content=candidate.row["content"],
        )

    def _to_compact_hits(
        self,
        ordered: list[SearchCandidate],
        limit: int,
    ) -> list[CompactSearchHit]:
        grouped: dict[str, list[SearchCandidate]] = defaultdict(list)
        for candidate in ordered:
            grouped[candidate.document_id].append(candidate)

        compact_hits: list[CompactSearchHit] = []
        seen_documents: set[str] = set()
        for candidate in ordered:
            if candidate.document_id in seen_documents:
                continue
            seen_documents.add(candidate.document_id)
            siblings = grouped[candidate.document_id]
            compact_hits.append(
                CompactSearchHit(
                    document_id=candidate.document_id,
                    title=candidate.row["title"],
                    source_url=candidate.row["source_url"],
                    score=round(candidate.final_score, 6),
                    best_passage=CompactPassage(
                        chunk_id=candidate.chunk_id,
                        section_path=candidate.row["section_path"],
                        excerpt=short_excerpt(candidate.row["content"]),
                        matched_concepts=candidate.matched_concepts,
                    ),
                    supporting_passages=[
                        CompactSupportingPassage(
                            chunk_id=sibling.chunk_id,
                            section_path=sibling.row["section_path"],
                        )
                        for sibling in siblings[1:4]
                    ],
                    why_matched=CompactMatchReason(
                        signals=self._match_signals(candidate),
                        matched_concepts=candidate.matched_concepts,
                    ),
                )
            )
            if len(compact_hits) == limit:
                break
        return compact_hits

    @staticmethod
    def _match_signals(candidate: SearchCandidate) -> list[str]:
        signals = sorted(candidate.branch_scores)
        if candidate.rerank_score:
            signals.append("rerank")
        return signals


def classify_query(query: str) -> QueryIntent:
    lowered = query.lower()
    if any(token in lowered for token in ("def ", "class ", "import ", "stack trace", "traceback", "code", "function")):
        return QueryIntent.CODE
    if any(token in lowered for token in ("taxonomy", "what is", "difference between", "when should", "concept")):
        return QueryIntent.CONCEPT
    return QueryIntent.GENERAL


def _accumulate(candidates: dict[str, SearchCandidate], rows: list[dict], branch_name: str) -> None:
    for rank, row in enumerate(rows, start=1):
        candidate = candidates.setdefault(
            row["chunk_id"],
            SearchCandidate(chunk_id=row["chunk_id"], document_id=row["document_id"], row=row),
        )
        candidate.branch_scores[branch_name] = 1.0 / (60 + rank)


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered
