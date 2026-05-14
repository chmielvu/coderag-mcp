from __future__ import annotations


def test_rebuild_catalog_creates_connected_tables(sample_service):
    stats = sample_service.stats()
    assert stats.documents == 2
    assert stats.chunks >= 2
    assert stats.concepts >= 3
    assert stats.relations >= stats.chunks


def test_browse_taxonomy_returns_hierarchical_rag(sample_service):
    rows = sample_service.browse_taxonomy(domain="retrieval", subdomain="rag")
    assert rows
    assert rows[0]["domain"] == "retrieval"
    assert rows[0]["subdomain"] == "rag"
    assert "graphrag" in rows[0]["topics"]
