# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when with code in this repository.

## Project Overview

codeRAG MCP is a FastMCP server backed by LanceDB for curated Python/TS/JS code examples with hybrid retrieval (FTS + vector) and mandatory reranking.

## Commands

```bash
# Install
uv pip install -e .

# Run MCP server (stdio mode)
coderag-mcp

# Run with custom config
CODERAG_EMBEDDER=remote CODERAG_RERANKER=remote CODERAG_EMBED_DIM=768 coderag-mcp

# Syntax check
python -m py_compile src/coderag_mcp/*.py
```

## Architecture

```
server.py (FastMCP entry point)
    └── service.py (CodeRAGService - orchestrates ingestion/search)
        ├── store.py (LanceDBStore - database operations)
        ├── embeddings.py (Embedder implementations)
        ├── rerankers.py (Reranker implementations)
        ├── text_processing.py (Parsing .py/.ts/.js/.ipynb/.md/.mdx)
        └── config.py (Settings, DomainCategory/TagCategory enums)
```

### Data Flow

**Ingestion:**
```
URL/Path → text_processing.parse_* → ParsedUnit → 
embeddings.embed_texts → ExampleRecord → store.upsert_examples
```

**Search (Hybrid + Rerank):**
```
Query → 3 parallel branches:
  1. FTS/BM25 on search_text
  2. Vector search on summary_vector
  3. Vector search on code_vector
→ RRF fusion + validated boost → Top 30 candidates →
Reranker.score → Final ranked results
```

### Key Design Points

- **ID = SHA1(source_url|title|code_text)[:16]** - prevents duplicates via merge_insert
- **Domain taxonomy**: 45 categories in `DomainCategory` enum (strict validation)
- **Tag taxonomy**: 30 categories in `TagCategory` enum
- **Embedding**: 768-dim via 4 parallel HF Spaces (configurable URLs)
- **Upsert**: LanceDB `merge_insert` prevents duplicates

## Environment Variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `CODERAG_EMBEDDER` | `remote` | Embedder type (`remote`, `hash`, `parallel`) |
| `CODERAG_RERANKER` | `remote` | Reranker type (`remote`, `token-overlap`) |
| `CODERAG_EMBED_DIM` | `768` | Embedding dimension |
| `CODERAG_EMBEDDER_URLS` | 4 HF Spaces | Comma-separated embedder URLs |
| `CODERAG_DB_PATH` | `.coderag_db` | LanceDB path |
| `CODERAG_TOP_K` | `5` | Final results limit |

## MCP Tools

| Tool | Purpose |
|------|---------|
| `ingest_local_path` | Ingest local files/dir with domain/tags |
| `ingest_github_urls` | Ingest GitHub URLs with domain/tags |
| `ingest_manifest` | Ingest YAML/JSON manifest |
| `search_examples` | Hybrid search with domain/framework/language filters |
| `list_examples` | List stored examples with filters |
| `get_example` | Fetch single example by ID |
| `inspect_schema` | Show LanceDB schema |
| `db_stats` | Show counts by domain/framework/language |

## Resources

- `coderag://config` - Server configuration
- `coderag://stats` - Database statistics

## Prompts

- `code_search` - Template for searching examples
- `framework_comparison` - Compare implementations across frameworks
- `indexing_guide` - Best practices for proper labeling

## Adding New Domain/Tag

Edit `config.py`:
1. Add to `DomainCategory` or `TagCategory` enum
2. Add recommended tags to `DOMAIN_TAG_SUGGESTIONS` mapping
3. Run syntax check

## Schema

See `SCHEMA.md` for detailed LanceDB table structure.