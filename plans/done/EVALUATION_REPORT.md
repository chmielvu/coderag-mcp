# codeRAG MCP Evaluation Report

**Purpose:** Assess current LanceDB tables, vector/FTS setup, schema design, and taxonomy for personal code/documentation recall.

**Date:** 2026-05-13

---

## Executive Summary

The codeRAG MCP is a well-architectured FastMCP server using LanceDB with hybrid retrieval (vector + FTS + reranking). For its stated purpose—a curated Python/TS/JS code catalog—it is **technically sound**. However, for **personal code recall** (the user's stated use case), significant gaps exist:

| Assessment Area | Current State | Suitability for Personal Code |
|-----------------|---------------|-------------------------------|
| **Vector Search** | Dual vectors (dense + code), 384-dim, IVF_PQ | ✅ Good |
| **FTS/BM25** | Full-text with positions, no stemming | ⚠️ Adequate but limited |
| **Schema** | Documents + Chunks + Concepts + Relations | ⚠️ Missing project context |
| **Taxonomy** | 13 rigid entries, strict validation | ❌ **Blocking issue** |
| **Chunking** | LangChain language-aware recursive | ⚠️ Good but not AST-based |
| **Hybrid Search** | Vector + FTS + Rerank | ✅ Excellent |

**Top 3 Recommendations:**
1. **Flexible Taxonomy System** - Replace rigid validation with user-defined tags + suggested categories
2. **AST-Based Chunking** - Tree-sitter for semantic code units (functions/classes)
3. **Project Context Metadata** - Add file_path, repository, timestamps for recall relevance

---

## Part 1: LanceDB Schema Assessment

### Current Tables

```
┌─────────────────────────────────────────────────────────────────────┐
│                         documents (13 fields)                        │
├─────────────────────────────────────────────────────────────────────┤
│ document_id (PK) | source_url | vendor | framework | language       │
│ domain | subdomain | topics[] | source_kind | title | source_hash   │
│ content_hash | catalog_text (FTS)                                     │
│ Indexes: vendor, framework, language, domain, subdomain (BITMAP)     │
│          topics (LABEL_LIST), catalog_text (FTS/BM25)                │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                         chunks (22 fields)                           │
├─────────────────────────────────────────────────────────────────────┤
│ chunk_id (PK) | document_id | title | source_url | vendor           │
│ framework | language | domain | subdomain | topics[] | source_kind  │
│ ordinal | chunk_kind | section_path | summary | content             │
│ lexical_text (FTS) | symbols[] | imports[]                          │
│ dense_vector (384-dim) | code_vector (384-dim) | token_count        │
│ Indexes: document_id, ordinal (BTREE), others (BITMAP)              │
│          symbols, imports, topics (LABEL_LIST)                       │
│          lexical_text (FTS/BM25)                                     │
│          dense_vector, code_vector (IVF_PQ if >256 rows)             │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                         concepts (7 fields)                          │
├─────────────────────────────────────────────────────────────────────┤
│ concept_id | kind | name | slug | parent_id | aliases[]             │
│ search_text (FTS)                                                    │
│ Indexes: kind, parent_id (BTREE), aliases (LABEL_LIST)               │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                         relations (8 fields)                         │
├─────────────────────────────────────────────────────────────────────┤
│ relation_id | from_type | from_id | to_type | to_id                 │
│ relation_type | weight | evidence                                    │
│ Indexes: from_id, to_id, relation_type (BTREE)                       │
└─────────────────────────────────────────────────────────────────────┘
```

### Strengths

1. **Dual Vector Strategy** - Separate dense_vector (semantic) and code_vector (code-specific) improves code recall
2. **Hybrid Search** - LanceDB's `search(query_type="hybrid")` combines vector + FTS automatically
3. **Relations Graph** - Concepts table with parent hierarchy enables semantic navigation
4. **Metadata Extraction** - symbols[] and imports[] extracted per chunk for filtering
5. **Upsert Pattern** - `merge_insert` prevents duplicates on document_id/chunk_id

### Weaknesses

| Gap | Impact on Personal Code Recall |
|-----|----------------------------|
| **No file_path** | Cannot filter by specific files/directories |
| **No repository context** | Cannot distinguish code from different projects |
| **No timestamps** | Cannot rank by "recently accessed" or "last modified" |
| **No user-defined tags** | Rigid taxonomy blocks personal categorization |
| **No chunk-level lineage** | Cannot trace chunk back to specific file/section |

### LanceDB Best Practices Comparison

| Feature | Current Implementation | Best Practice | Recommendation |
|---------|------------------------|---------------|----------------|
| **Vector Dimension** | 384 (Qwen3) | 768-1024 for code | Upgrade to voyage-code-3 (1024) |
| **Index Type** | IVF_PQ (>256) | IVF_PQ correct for <1M | ✅ Appropriate |
| **FTS Stemming** | Disabled | Enable for English | Add stemming option |
| **Boolean FTS** | Not available | LanceDB limitation | Use scalar filters + FTS |
| **Scalar Indexes** | BITMAP/BTREE | BTREE for equality, BITMAP for low-cardinality | ✅ Correct |

---

## Part 2: Vector & FTS Setup Assessment

### Embedding Configuration

```python
# Current: Cloudflare Qwen3-embedding-0.6b
model = "@cf/qwen/qwen3-embedding-0.6b"
dimension = 384
provider = CloudflareEmbeddingProvider(
    account_id=settings.cloudflare_account_id,
    api_token=settings.cloudflare_api_token,
    batch_size=50,  # Good for throughput
    timeout_seconds=30.0
)
```

**Assessment:**
- 384 dimensions is **low for code retrieval** - practitioners recommend 768-1024
- Cloudflare free tier is cost-effective but limited to specific models
- No embedding caching - re-embeds identical content on each update

**Alternative Models for Code:**

| Model | Dimension | MTEB Code Score | Cost | Suitability |
|-------|-----------|-----------------|------|-------------|
| voyage-code-3 | 1024 | Best-in-class | $$$ | **Recommended for production** |
| OpenAI text-embedding-3-small | 1536 | Good | $ | Cost-effective alternative |
| Qwen3-embedding-0.6b | 384 | Adequate | Free | Current - acceptable for development |

### FTS/BM25 Configuration

```python
# Current: LanceDB FTS
table.create_fts_index(
    "lexical_text",
    with_position=True,  # Phrase queries
    lower_case=True,
    stem=False,          # No stemming
    remove_stop_words=False,
    max_token_length=80
)
```

**Strengths:**
- Position-aware indexing enables phrase queries
- Lower-case normalization handles case-insensitive search

**Weaknesses:**
- No stemming reduces recall for variants ("embedding" vs "embeddings")
- No stop word removal increases noise
- LanceDB lacks boolean operators (AND/OR/NOT) in FTS

**Recommendation:**
- Add `stem=True` for English content
- Combine FTS with scalar filters for boolean-like behavior

### Hybrid Search Implementation

```python
# Current: LanceDB hybrid
builder = (
    self.table("chunks")
    .search(query_type="hybrid", vector_column_name="dense_vector", fts_columns="lexical_text")
    .text(query)
    .vector(vector)
)
```

**Assessment:**
- Correctly uses LanceDB's native hybrid search
- Automatically applies RRF (Reciprocal Rank Fusion) for combining scores
- Filter applied before search - efficient

**Optimization Opportunities:**
- Consider adding `code_vector` to hybrid search as third branch
- Tune RRF weights (currently default k=60)

---

## Part 3: Chunking Strategy Assessment

### Current Implementation

```python
# chunking.py - LangChain RecursiveCharacterTextSplitter
LANGUAGE_MAP = {
    "python": Language.PYTHON,
    "typescript": Language.TS,
    "javascript": Language.JS,
    "markdown": Language.MARKDOWN,
}

splitter = RecursiveCharacterTextSplitter.from_language(
    language=langchain_lang,
    chunk_size=512,  # tokens
    chunk_overlap=50  # 10% overlap
)
```

**Strengths:**
- Language-aware separators preserve function/class boundaries
- 512 tokens + 50 overlap is industry standard
- Notebook chunking groups markdown context with code cells

**Weaknesses:**
- **Not AST-based** - splits on text patterns, not semantic boundaries
- May split mid-function if function exceeds chunk_size
- No repository-level context (file structure, imports graph)

### AST-Based Chunking Comparison

| Approach | How It Works | Retrieval Quality | Implementation |
|----------|-------------|-------------------|----------------|
| **Current (Recursive)** | Split on language separators | ⚠️ Good | LangChain (simple) |
| **AST-based (tree-sitter)** | Parse syntax tree, extract semantic units | ✅ **Excellent** | tree-sitter-languages |
| **Repository maps (Aider)** | Summarize files, create skeleton | ✅ Excellent for navigation | Custom |

**Practitioner Research Finding:**

> **Continue.dev** (open-source AI code assistant) uses:
> - voyage-code-3 embeddings (1024-dim)
> - **Tree-sitter for AST-based chunking**
> - LanceDB for storage
> - MCP server architecture
>
> Their chunking extracts: functions, classes, methods as discrete units
>
> **Sourcegraph Cody** (enterprise) moved to BM25-only search, dropping embeddings entirely for code search - achieving comparable results with simpler architecture.

### Recommended Chunking Improvements

1. **Add tree-sitter AST chunking** (priority 1):
   ```python
   # Example structure for AST chunking
   from tree_sitter_languages import get_parser
   
   def ast_chunk(code: str, language: str) -> list[ChunkUnit]:
       parser = get_parser(language)
       tree = parser.parse(code.encode())
       # Extract: function_definitions, class_definitions, method_definitions
       return [extract_semantic_unit(node) for node in semantic_nodes]
   ```

2. **Add file-level granularity** (priority 2):
   - Store both chunk-level and file-level summaries
   - Enable "find files matching X" before diving into chunks

3. **Preserve import context**:
   - Include full import block in each code chunk
   - Enables LLM to understand dependencies without full file

---

## Part 4: Taxonomy Evaluation

### Current Taxonomy Structure

```python
# taxonomy.py - 13 entries across 4 domains
_TAXONOMY = (
    # retrieval (5 subdomains)
    TaxonomyEntry("retrieval", "rag", ("graphrag", "hybrid-search", "citation-grounding")),
    TaxonomyEntry("retrieval", "vector-databases", ("lancedb", "qdrant", "milvus")),
    TaxonomyEntry("retrieval", "reranking", ("cross-encoders", "colbert")),
    TaxonomyEntry("retrieval", "embeddings", ("code-embeddings", "semantic-search")),
    TaxonomyEntry("retrieval", "search", ("bm25", "fts", "query-rewriting")),
    
    # agent-systems (3 subdomains)
    TaxonomyEntry("agent-systems", "mcp", ("tool-design", "tool-routing")),
    TaxonomyEntry("agent-systems", "coding-agents", ("retrieval-policy", "code-search")),
    TaxonomyEntry("agent-systems", "tool-calling", ("function-calling", "structured-output")),
    
    # models (2 subdomains)
    TaxonomyEntry("models", "llms", ("reasoning-models", "inference")),
    TaxonomyEntry("models", "prompting", ("prompt-templates", "system-prompts")),
    
    # data (3 subdomains)
    TaxonomyEntry("data", "ingestion", ("manifest-design", "source-curation")),
    TaxonomyEntry("data", "chunking", ("code-chunking", "markdown-chunking")),
    TaxonomyEntry("data", "evaluation", ("ragas", "retrieval-eval")),
)
```

### Validation Flow

```python
# sources.py - validation blocks ingestion if taxonomy doesn't match
domain, subdomain, topics = validate_taxonomy(metadata.domain, metadata.subdomain, metadata.topics)
# Raises ValueError if unsupported path: "Unsupported taxonomy path: {domain}/{subdomain}"
# Raises ValueError if unsupported topics: "Unsupported topics for X/Y: topic_name"
```

### Assessment

**For Curated Catalogs:** ✅ Appropriate - ensures consistent categorization

**For Personal Code Recall:** ❌ **Blocking Issue**

| Problem | User Impact |
|---------|-------------|
| Only 4 domains | Cannot tag web-development, data-science, infrastructure, testing |
| Strict validation | Cannot ingest code that doesn't fit predefined categories |
| No user tags | Personal categorization preferences blocked |
| No auto-detection | Must manually specify domain/subdomain for every source |

### Missing Domains for Personal Code

```
web-frontend     → react, vue, svelte, css, ui-components
web-backend      → fastapi, express, django, apis, auth
data-science     → pandas, numpy, visualization, jupyter
ml-ai            → pytorch, tensorflow, sklearn, models
infrastructure   → docker, kubernetes, terraform, ci-cd
testing-qa       → pytest, unittest, mocking, tdd
security         → auth, encryption, secrets, compliance
devtools         → cli, editors, git, debugging
```

### Recommended Taxonomy System

**Option 1: Dual Taxonomy (Recommended)**
```python
# Allow both curated and personal
class TaxonomyMode(StrEnum):
    CURATED = "curated"    # Must match predefined taxonomy
    PERSONAL = "personal"  # User-defined, validated only for format

# Add user_tags field separate from curated topics
class ChunkRecord:
    curated_topics: list[str]  # From taxonomy if applicable
    user_tags: list[str]       # User-defined, free-form
```

**Option 2: Auto-Detection**
```python
# Infer domain from framework/language heuristics
DOMAIN_HEURISTICS = {
    "react": ("web-frontend", "ui-components"),
    "fastapi": ("web-backend", "apis"),
    "pytorch": ("ml-ai", "models"),
    "pytest": ("testing-qa", "unit-testing"),
}
```

**Option 3: Remove Validation**
- Accept any domain/subdomain combination
- Build taxonomy organically from usage patterns
- Periodically consolidate emerging patterns

---

## Part 5: Alternative Solutions Comparison

### Practitioner Approaches

| System | Vector DB | Chunking | Embedding | Key Differentiator |
|--------|-----------|----------|-----------|---------------------|
| **Continue.dev** | LanceDB | **tree-sitter AST** | voyage-code-3 (1024) | Open-source, MCP-based |
| **Aider** | None | Repository maps | Not used | 98% token reduction via skeletons |
| **Sourcegraph Cody** | None | File-level | Not used | BM25-only, dropped embeddings |
| **Cognee** | Graph DB | Semantic | Multiple | 14 search modes, knowledge graph |

### Key Learnings from Practitioners

1. **AST-based chunking is #1 improvement** - Continue.dev and LanceDB blog both emphasize this

2. **Repository maps beat chunk-level for navigation** - Aider's approach shows file summaries > code chunks for finding context

3. **BM25-only works well for code** - Sourcegraph's move away from embeddings suggests simpler may be better

4. **Knowledge graphs enhance recall** - Cognee's relations between concepts enables multi-hop retrieval

### LanceDB-Specific Advice

From LanceDB blog on code RAG:

> "Use tree-sitter to extract semantic code units (functions, classes) rather than arbitrary text splits. This preserves:
> - Function signatures and docstrings together
> - Class definitions with their methods
> - Import context that makes code runnable"

---

## Part 6: Prioritized Recommendations

### Priority 1: Flexible Taxonomy (Blocking Issue)

**Problem:** Cannot ingest personal code that doesn't match 13 predefined categories

**Solution:** Dual taxonomy system
```python
# schema change
user_tags: list[str]  # Add to documents and chunks

# validation change  
if mode == "curated":
    validate_taxonomy(domain, subdomain, topics)
elif mode == "personal":
    # Only validate format (slugify), no content validation
    pass
```

**Effort:** Medium - schema migration + validation refactor

---

### Priority 2: AST-Based Chunking

**Problem:** Current recursive splitting may fragment semantic code units

**Solution:** Add tree-sitter chunker option
```python
# Add to chunking.py
from tree_sitter_languages import get_parser

def ast_chunk_source(loaded: LoadedSource, settings: Settings) -> list[ChunkDraft]:
    if loaded.content_type != "code":
        return _chunk_source(loaded, ...)  # Use existing for non-code
    
    parser = get_parser(loaded.metadata.language)
    tree = parser.parse(loaded.content.encode())
    return extract_semantic_chunks(tree, loaded)
```

**Effort:** Medium - new dependency + chunking logic

---

### Priority 3: Project Context Metadata

**Problem:** Cannot filter by project/repository/file for personal recall

**Solution:** Add context fields
```python
# schema changes
repository: str       # "my-project", "work-codebase"
relative_path: str    # "src/utils/helpers.py"
last_modified: str    # ISO timestamp
access_count: int     # For ranking frequently accessed
```

**Effort:** Low - schema addition only

---

### Priority 4: Higher-Dimension Embeddings

**Problem:** 384-dim embeddings are below recommended for code retrieval

**Solution:** Upgrade to voyage-code-3 (1024-dim) or OpenAI text-embedding-3-small (1536)

**Considerations:**
- Cloudflare free tier locks you to Qwen3-0.6b (384-dim)
- voyage-code-3 requires Voyage AI API key (~$0.12/1M tokens)
- OpenAI requires OpenAI API key (~$0.02/1M tokens for small model)

**Effort:** Medium - embedder refactor + re-embed all content

---

### Priority 5: File-Level Granularity

**Problem:** Only chunk-level retrieval, no file-level navigation

**Solution:** Add file summaries similar to Aider's repository maps

```python
# Add file_summaries table
file_summary_id: str
document_id: str
summary: str         # 2-3 sentence file description
symbols_defined: list[str]  # All functions/classes in file
imports_used: list[str]
dense_vector: vector
```

**Effort:** Medium - new table + summarization logic

---

### Priority 6: Embedding Caching

**Problem:** Re-embeds identical content on each update

**Solution:** Cache by content_hash
```python
# Add embedding cache
embedding_cache: dict[str, list[float]]  # content_hash → vector

def embed_with_cache(texts: list[str], hashes: list[str]) -> list[list[float]]:
    cached = [cache.get(h) for h in hashes]
    to_embed = [t for t, c in zip(texts, cached) if c is None]
    new_embeddings = embedder.embed_texts(to_embed)
    # Update cache...
```

**Effort:** Low - caching layer

---

## Part 7: Migration Path

### Phase 1: Non-Breaking Changes (Can do now)

1. Add `user_tags` field to schema (optional, no validation)
2. Add `repository`, `relative_path` fields (optional)
3. Enable FTS stemming
4. Add embedding caching

### Phase 2: Breaking Changes (Requires re-ingest)

1. Upgrade to 1024-dim embeddings (dimension change)
2. Switch to AST-based chunking (chunk boundaries change)
3. Implement flexible taxonomy validation

### Recommended Approach

1. **Export current data** - CLI command to export documents/chunks as manifest
2. **Drop and recreate tables** - `coderag-mcp reset-db`
3. **Re-ingest with new schema** - Use exported manifest with updated metadata
4. **Verify with tests** - Run retrieval evaluation before/after comparison

---

## Conclusion

The codeRAG MCP is technically well-implemented for curated catalog use. For personal code recall, the **rigid taxonomy is the primary blocker** - preventing ingestion of code that doesn't fit 13 predefined categories.

**Immediate Actions:**
1. Remove or relax taxonomy validation to allow personal tags
2. Add project context metadata (repository, file_path)
3. Consider AST-based chunking upgrade

**Architecture Assessment:** LanceDB is appropriate for personal scale (<1M chunks). Hybrid search with reranking is production-grade. The dual vector strategy (semantic + code) is forward-thinking.

**Final Rating:**
- **For curated catalog:** 8/10 - Production ready with minor optimizations
- **For personal code recall:** 4/10 - Blocked by taxonomy, missing project context