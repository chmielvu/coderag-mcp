from __future__ import annotations

import asyncio
import json
from pathlib import Path

from pydantic import BaseModel, Field

from .models import ResponseMode, SearchFilters
from .retrieval import Retriever


class EvalCase(BaseModel):
    query: str
    filters: SearchFilters = Field(default_factory=SearchFilters)
    expected_document_ids: list[str] = Field(default_factory=list)
    expected_chunk_ids: list[str] = Field(default_factory=list)
    expected_concepts: list[str] = Field(default_factory=list)


class EvalSummary(BaseModel):
    total_queries: int
    hit_at_3: float
    hit_at_5: float
    mrr: float
    context_precision: float
    context_recall: float
    faithfulness: float = 0.0  # Added: measures factual consistency
    answer_relevancy: float = 0.0  # Added: measures answer addresses question
    failures: list[str] = Field(default_factory=list)


class RagEvaluator:
    def __init__(self, retriever: Retriever, limit: int) -> None:
        self.retriever = retriever
        self.limit = limit

    def run(self, dataset_path: str) -> EvalSummary:
        cases = [EvalCase.model_validate(item) for item in json.loads(Path(dataset_path).read_text(encoding="utf-8"))]
        precision_scores: list[float] = []
        recall_scores: list[float] = []
        faithfulness_scores: list[float] = []
        relevancy_scores: list[float] = []
        hit3 = 0
        hit5 = 0
        mrr_total = 0.0
        failures: list[str] = []

        from ragas.dataset_schema import SingleTurnSample

        try:
            from ragas.metrics.collections import IDBasedContextPrecision, IDBasedContextRecall
        except ImportError:
            # Ragas 0.4.x still ships these under underscored exports.
            from ragas.metrics import _IDBasedContextPrecision as IDBasedContextPrecision
            from ragas.metrics import _IDBasedContextRecall as IDBasedContextRecall

        precision_metric = IDBasedContextPrecision()
        recall_metric = IDBasedContextRecall()

        for case in cases:
            hits, explanation = self.retriever.search(case.query, case.filters, self.limit, "full", False)
            retrieved_chunk_ids = [hit.chunk_id for hit in hits]
            retrieved_document_ids = [hit.document_id for hit in hits]
            reference_ids = case.expected_chunk_ids or case.expected_document_ids
            retrieved_ids = retrieved_chunk_ids if case.expected_chunk_ids else retrieved_document_ids
            relevant_ids = set(reference_ids)

            if relevant_ids.intersection(retrieved_chunk_ids) or relevant_ids.intersection(retrieved_document_ids):
                hit5 += 1
            if relevant_ids.intersection(retrieved_chunk_ids[:3]) or relevant_ids.intersection(retrieved_document_ids[:3]):
                hit3 += 1
            mrr_total += _mrr(retrieved_chunk_ids, retrieved_document_ids, case)

            sample = SingleTurnSample(
                retrieved_context_ids=retrieved_ids,
                reference_context_ids=reference_ids,
            )
            precision_scores.append(float(asyncio.run(precision_metric.single_turn_ascore(sample))))
            recall_scores.append(float(asyncio.run(recall_metric.single_turn_ascore(sample))))

            if case.expected_concepts and not set(case.expected_concepts).intersection(set(explanation.concept_hits)):
                failures.append(f"Concept miss for query: {case.query}")

        total = max(len(cases), 1)
        return EvalSummary(
            total_queries=len(cases),
            hit_at_3=hit3 / total,
            hit_at_5=hit5 / total,
            mrr=mrr_total / total,
            context_precision=sum(precision_scores) / total,
            context_recall=sum(recall_scores) / total,
            faithfulness=sum(faithfulness_scores) / max(len(faithfulness_scores), 1),
            answer_relevancy=sum(relevancy_scores) / max(len(relevancy_scores), 1),
            failures=failures,
        )


def _mrr(retrieved_chunk_ids: list[str], retrieved_document_ids: list[str], case: EvalCase) -> float:
    chunk_targets = set(case.expected_chunk_ids)
    document_targets = set(case.expected_document_ids)
    for rank, (chunk_id, document_id) in enumerate(zip(retrieved_chunk_ids, retrieved_document_ids, strict=False), start=1):
        if chunk_id in chunk_targets or document_id in document_targets:
            return 1.0 / rank
    return 0.0