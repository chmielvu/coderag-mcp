# coderag-mcp

`coderag-mcp` is a personal, LanceDB-backed MCP server for curated code and framework guidance. The cutover architecture is built around connected `documents`, `chunks`, `concepts`, and `relations` tables so agents can retrieve grounded examples, browse taxonomy, and inspect why a result ranked highly without relying on ad hoc glue code.

## What changed

- The old flat `examples` table is gone.
- Ingestion is now manifest-first and taxonomy-enforced.
- Retrieval is LanceDB-native hybrid search plus code-vector search, relation expansion, and mandatory reranking.
- MCP responses support `compact` and `full` modes.
- Evaluation uses a lightweight Ragas-based harness with ID metrics plus project-level hit@k and MRR.

## Architecture

### Tables

- `documents`: source-level provenance and catalog metadata
- `chunks`: retrieval units with lexical text plus `dense_vector` and `code_vector`
- `concepts`: taxonomy nodes and dynamic framework/API/symbol nodes
- `relations`: typed edges such as `HAS_CHUNK`, `HAS_TOPIC`, `USES_API`, and `PRECEDES`

### Retrieval flow

1. Classify query as `general`, `code`, or `concept`
2. Search `concepts` FTS for taxonomy hints
3. Run LanceDB hybrid search on `chunks.lexical_text + dense_vector`
4. Add `code_vector` search for code-oriented queries
5. Expand with relation-linked or same-document neighboring chunks
6. Rerank with the remote cross-encoder
7. Apply a bounded metadata bonus:
   - matched concept `+0.03`
   - validated `+0.02`
   - official trust tier `+0.02`

## Manifest format

Catalog rebuilds and ingests run from a JSON or YAML manifest.

```json
{
  "sources": [
    {
      "path": "/abs/path/to/file.md",
      "vendor": "lancedb",
      "framework": "lancedb",
      "language": "python",
      "domain": "retrieval",
      "subdomain": "rag",
      "topics": ["graphrag", "hybrid-search", "citation-grounding"],
      "source_kind": "docs",
      "trust_tier": "official"
    }
  ]
}
```

Rules:

- Exactly one of `path` or `url` is required.
- `domain`, `subdomain`, and `topics` must match the built-in taxonomy.
- Invalid taxonomy combinations fail the run.

## CLI

`coderag-mcp --help` shows the full CLI. Running `coderag-mcp` without a command prints that help instead of starting the server.

```bash
coderag-mcp --help
coderag-mcp server
coderag-mcp rebuild-catalog path/to/manifest.json
coderag-mcp ingest-sources path/to/manifest.json
coderag-mcp batch-ingest path/to/manifest.json
coderag-mcp build-relations
coderag-mcp run-eval evals/retrieval_gold.sample.json
coderag-mcp stats
coderag-mcp inspect-schema
coderag-mcp inspect-table chunks --limit 5
coderag-mcp inspect-document <document_id> --include-chunks
coderag-mcp inspect-chunk <chunk_id> --include-document
coderag-mcp inspect-relations <target_id>
coderag-mcp search "query rewriting" --mode compact
coderag-mcp explain-search "query rewriting"
```

## MCP tools

- `search_examples`
- `get_chunk`
- `get_document`
- `browse_taxonomy`
- `explain_search`

The MCP is intentionally retrieval-focused. For batch ingest, rebuilds, stats, schema inspection, and other local admin work, use the CLI instead. The server instructions now point agents at `coderag-mcp --help`.

`search_examples` accepts the same filter surface everywhere:

- `domain`
- `subdomain`
- `topics`
- `framework`
- `language`
- `vendor`
- `source_kind`
- `validated`
- `trust_tier`

Result modes:

- `compact`: document-deduped results with one `best_passage` and a small `supporting_passages` list
- `full`: chunk-level ranked hits with full chunk content

## Environment

Key settings:

- `CODERAG_DB_PATH`
- `CODERAG_EMBEDDER_URLS`
- `CODERAG_RERANKER_URLS`
- `CODERAG_EMBEDDER_MODEL`
- `CODERAG_RERANKER_MODEL`
- `CODERAG_TOP_K`
- `CODERAG_HYBRID_LIMIT`
- `CODERAG_CODE_LIMIT`
- `CODERAG_RELATION_LIMIT`
- `CODERAG_RERANK_LIMIT`

Server startup runs a self-check against LanceDB tables and the remote embedder/reranker. Missing tables, missing indexes, or unavailable providers fail fast.

## Evaluation

The default eval harness lives in `src/coderag_mcp/evaluation.py` and uses:

- project metrics: `hit@3`, `hit@5`, `MRR`
- Ragas ID metrics: `context_precision`, `context_recall`

The sample dataset in `evals/retrieval_gold.sample.json` is a template only. Replace the placeholder IDs after rebuilding the catalog with your own curated corpus.
