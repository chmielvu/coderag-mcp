# CodeRAG Schema

## Overview

The cutover schema is a connected LanceDB catalog optimized for personal, high-trust retrieval rather than backward compatibility. Retrieval happens primarily from `chunks`, but `documents`, `concepts`, and `relations` are first-class so the MCP can expose provenance, taxonomy, and explainability.

## Tables

### `documents`

One row per curated source.

- `document_id`
- `source_url`
- `vendor`
- `framework`
- `language`
- `domain`
- `subdomain`
- `topics[]`
- `source_kind`
- `trust_tier`
- `title`
- `validated`
- `source_hash`
- `content_hash`
- `catalog_text`

Indexes:

- `FTS(catalog_text)`
- `BITMAP(vendor, framework, language, domain, subdomain, source_kind, trust_tier, validated)`
- `LABEL_LIST(topics)`

### `chunks`

Primary retrieval table.

- `chunk_id`
- `document_id`
- `title`
- `source_url`
- `vendor`
- `framework`
- `language`
- `domain`
- `subdomain`
- `topics[]`
- `source_kind`
- `trust_tier`
- `validated`
- `ordinal`
- `chunk_kind`
- `section_path`
- `summary`
- `content`
- `lexical_text`
- `symbols[]`
- `imports[]`
- `dense_vector`
- `code_vector`
- `token_count`

Indexes:

- `FTS(lexical_text)` with code-oriented BM25 settings
- `IVF_PQ(dense_vector, metric=cosine)`
- `IVF_PQ(code_vector, metric=cosine)`
- `BTREE(document_id, ordinal)`
- `BITMAP(vendor, framework, language, domain, subdomain, source_kind, trust_tier, chunk_kind, validated)`
- `LABEL_LIST(topics, symbols, imports)`

### `concepts`

Taxonomy and dynamic graph nodes.

- `concept_id`
- `kind`
- `name`
- `slug`
- `parent_id`
- `aliases[]`
- `search_text`

Kinds:

- `domain`
- `subdomain`
- `topic`
- `framework`
- `api`
- `symbol`

Indexes:

- `FTS(search_text)`
- `BITMAP(kind)`
- `BTREE(parent_id)`
- `LABEL_LIST(aliases)`

### `relations`

Typed edges connecting documents, chunks, and concepts.

- `relation_id`
- `from_type`
- `from_id`
- `to_type`
- `to_id`
- `relation_type`
- `weight`
- `evidence`

Relation types:

- `HAS_CHUNK`
- `BELONGS_TO`
- `HAS_TOPIC`
- `USES_API`
- `IMPORTS_SYMBOL`
- `RELATED_TO`
- `PRECEDES`

Indexes:

- `BTREE(from_id, to_id)`
- `BITMAP(relation_type)`

## Taxonomy model

The hierarchy is fixed as:

`domain -> subdomain -> topics[]`

Example:

- `domain="retrieval"`
- `subdomain="rag"`
- `topics=["graphrag", "hybrid-search", "citation-grounding"]`

This keeps GraphRAG logically under RAG instead of as a disconnected top-level bucket.

## Search contract

`search_examples` returns ranked chunk hits in two modes:

- `compact`: document-deduped results with one `best_passage` and a short `supporting_passages` list
- `full`: chunk-level ranked hits with full chunk content

The canonical fetch flow is:

1. `search_examples`
2. `get_chunk` or `get_document`
3. `explain_search` when debugging ranking behavior
