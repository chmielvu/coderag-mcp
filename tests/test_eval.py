from __future__ import annotations

import json


def test_run_eval_uses_ragas_id_metrics(sample_service, tmp_path):
    hit = sample_service.search_examples("GraphRAG hybrid-search with bm25", mode="full")[0][0]
    dataset_path = tmp_path / "eval.json"
    dataset_path.write_text(
        json.dumps(
            [
                {
                    "query": "GraphRAG hybrid-search with bm25",
                    "filters": {"domain": "retrieval", "subdomain": "rag"},
                    "expected_document_ids": [hit.document_id],
                    "expected_chunk_ids": [hit.chunk_id],
                }
            ]
        ),
        encoding="utf-8",
    )
    summary = sample_service.run_eval(str(dataset_path))
    assert summary.total_queries == 1
    assert summary.hit_at_5 == 1.0
    assert summary.context_precision >= 0.0
    assert summary.context_recall >= 0.0
