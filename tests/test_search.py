from __future__ import annotations

from coderag_mcp.models import SearchFilters


def test_search_examples_supports_compact_and_full(sample_service):
    filters = SearchFilters(domain="retrieval", subdomain="rag")
    compact, explanation = sample_service.search_examples(
        "GraphRAG hybrid-search with bm25",
        filters=filters,
        mode="compact",
        include_related=True,
    )
    full, _ = sample_service.search_examples(
        "GraphRAG hybrid-search with bm25",
        filters=filters,
        mode="full",
        include_related=True,
    )
    assert compact
    assert compact[0].best_passage.chunk_id
    assert compact[0].best_passage.excerpt
    assert compact[0].supporting_passages
    assert full[0].content
    assert explanation.hybrid_candidates
    assert len({hit.document_id for hit in compact}) == len(compact)


def test_compact_groups_multiple_chunks_from_same_document(sample_service):
    compact, _ = sample_service.search_examples(
        "GraphRAG reranking query rewriting",
        mode="compact",
        limit=1,
    )
    full, _ = sample_service.search_examples(
        "GraphRAG reranking query rewriting",
        mode="full",
        limit=3,
    )
    assert compact
    assert compact[0].document_id == full[0].document_id
    assert compact[0].best_passage.chunk_id == full[0].chunk_id
    assert all(
        passage.chunk_id != compact[0].best_passage.chunk_id
        for passage in compact[0].supporting_passages
    )


def test_get_chunk_and_document_return_connected_views(sample_service):
    hit = sample_service.search_examples("reciprocal rank fusion", mode="full")[0][0]
    chunk = sample_service.get_chunk(hit.chunk_id)
    document = sample_service.get_document(hit.document_id, include_chunks=True)
    assert chunk is not None
    assert document is not None
    assert document["chunks"]
