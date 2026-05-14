from __future__ import annotations

import json
from pathlib import Path

import pytest

from coderag_mcp.config import Settings
from coderag_mcp.service import CodeRAGService
from coderag_mcp.utils import tokenize


class FakeEmbedder:
    dimension = 8

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        rows = []
        for text in texts:
            tokens = tokenize(text)
            values = [0.0] * self.dimension
            for token in tokens:
                values[hash(token) % self.dimension] += 1.0
            rows.append(values)
        return rows

    def embed_query(self, query: str) -> list[float]:
        """Embed a single query."""
        results = self.embed_texts([query])
        return results[0] if results else [0.0] * self.dimension

    def healthcheck(self) -> None:
        return None


class FakeReranker:
    def score(self, query: str, documents: list[str]) -> list[float]:
        query_terms = set(tokenize(query))
        scores = []
        for document in documents:
            overlap = len(query_terms.intersection(set(tokenize(document))))
            scores.append(float(overlap))
        return scores

    def healthcheck(self) -> None:
        return None


@pytest.fixture
def sample_service(tmp_path: Path) -> CodeRAGService:
    sources_dir = tmp_path / "sources"
    sources_dir.mkdir()
    (sources_dir / "graph_rag.md").write_text(
        "# GraphRAG retrieval\n\n## Overview\n\nGraphRAG belongs under RAG and works best with hybrid-search, bm25, and reranking.\n\n## Query Planning\n\nUse query rewriting before retrieval when GraphRAG prompts are underspecified.\n\n## Ranking\n\nCombine lexical search with reranking so the best passage wins.\n",
        encoding="utf-8",
    )
    (sources_dir / "rank_fusion.py").write_text(
        "from lancedb import connect\n\n\ndef reciprocal_rank_fusion(ranks: list[int]) -> float:\n    return sum(1 / (60 + rank) for rank in ranks)\n",
        encoding="utf-8",
    )
    manifest = {
        "sources": [
            {
                "path": str(sources_dir / "graph_rag.md"),
                "vendor": "lancedb",
                "framework": "lancedb",
                "language": "python",
                "domain": "retrieval",
                "subdomain": "rag",
                "topics": ["graphrag", "hybrid-search", "citation-grounding"],
                "source_kind": "docs",
                "trust_tier": "official",
            },
            {
                "path": str(sources_dir / "rank_fusion.py"),
                "vendor": "lancedb",
                "framework": "lancedb",
                "language": "python",
                "domain": "retrieval",
                "subdomain": "reranking",
                "topics": ["cross-encoders", "result-fusion"],
                "source_kind": "repo",
                "trust_tier": "credible",
            },
        ]
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    # Updated Settings with Voyage embedder and Cloudflare reranker
    settings = Settings(
        db_path=str(tmp_path / "db"),
        embed_dim=8,
        embedder_name="voyage",
        reranker_name="cloudflare",
        voyage_api_key="test-voyage-key",
        cloudflare_account_id="test-account-id",
        cloudflare_api_token="test-api-token",
        chunk_size=512,
        chunk_overlap=50,
        request_timeout_seconds=1.0,
    )
    service = CodeRAGService(settings, embedder=FakeEmbedder(), reranker=FakeReranker())
    service.rebuild_catalog(str(manifest_path))
    return service