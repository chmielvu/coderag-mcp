# RAG Implementation Analysis & Recommendations for codeRAG MCP

**Date:** 2026-05-13  
**Scope:** Comprehensive evaluation of retrieval strategies, reranking, advanced techniques feasibility  
**References:** NirDiamant/RAG_Techniques, lancedb/vectordb-recipes, athina-ai/rag-cookbooks, Qdrant RAG docs

---

## Executive Summary

codeRAG MCP implements a **Tier 1.5** RAG system (hybrid + reranking + metadata filtering) with sophisticated code-specific features. The architecture is well-designed for its domain (curated code cookbooks), but has clear gaps in query transformation, evaluation completeness, and adaptive retrieval.

**Key Findings:**
- ✅ Strong: AST-based chunking, dual embeddings (dense + code), hybrid search, cross-encoder reranking
- ⚠️ Moderate: No custom RRF tuning, no query transformation, incomplete evaluation metrics
- ❌ Missing: HyDE/CRAG would add latency without benefit; agentic RAG would unlock multi-step research

**Top Recommendations:**
1. **Implement Agentic RAG** - MCP tools are already agent-ready; wrap in orchestrator for complex queries
2. **Complete Evaluation Metrics** - Add faithfulness/answer_relevancy via RAGAS
3. **Add Query Decomposition** (optional) - Smart routing for complex multi-intent queries
4. **Tune HNSW Parameters** - Expose ef/m for recall optimization

---

## 1. Current Implementation Analysis

### 1.1 Chunking Strategy

**Status: ✅ STRONG - AST-aware semantic chunking**

| Aspect | Implementation | Best Practice Alignment |
|--------|---------------|------------------------|
| **Primary method** | AST parsing for Python/TS/JS (function/class level) | ✅ Semantic chunking - matches best practice |
| **Fallback** | LangChain RecursiveCharacterTextSplitter (512 tokens, 50 overlap) | ✅ Standard fallback |
| **Special handling** | Notebook cell-aware chunking with markdown context | ✅ Domain-appropriate |
| **Metadata extraction** | Imports, symbols, docstrings stored per chunk | ✅ Enables code-specific search |

**Key files:** `chunking.py:100-118` (AST), `config.py:45-46` (size/overlap)

**Weaknesses:**
- No **hierarchical/parent-child chunking** - large functions get split without parent context
- No **late chunking** (Jina) - embeddings don't preserve full-document context
- Fixed size limits (512 tokens) not adaptive to content type

**Recommendation:** 
- Consider hierarchical chunking for long-form tutorials (>5K tokens)
- Implement adaptive sizing: smaller for dense code, larger for prose documentation

---

### 1.2 Embedding Strategy

**Status: ✅ STRONG - Code-specific model with dual embeddings**

| Aspect | Implementation | Best Practice |
|--------|---------------|---------------|
| **Model** | Voyage AI `voyage-code-3` (1024 dim) | ✅ Code-specialized embedding model |
| **Dual vectors** | `dense_vector` (title+summary+content) + `code_vector` (content only) | ✅ Multi-vector approach |
| **Input type** | `"query"` vs `"document"` differentiation | ✅ Voyage best practice |
| **Batch processing** | 100 texts per batch with retry logic | ✅ Production-ready |

**Key files:** `embeddings.py:55-135`, `catalog.py:184-190`

**Weaknesses:**
- No **Matryoshka embeddings** - can't truncate dimension for latency optimization
- No **embedding fine-tuning** - relies on pre-trained only
- Fixed dimension (1024) - no flexibility for smaller dims

**Recommendation:**
- Consider `voyage-code-3` with `output_dimension=256` for fast queries (if Voyage supports)
- Evaluate `BAAI/bge-m3` as alternative (supports dense+sparse+ColBERT in one)

---

### 1.3 Hybrid Search

**Status: ⚠️ MODERATE - Good foundation but black-box fusion**

| Aspect | Implementation | Best Practice |
|--------|---------------|---------------|
| **Architecture** | LanceDB native hybrid (FTS + dense_vector) | ✅ Industry standard |
| **Multi-branch** | Hybrid + code_vector + concept FTS + relation expansion | ✅ Excellent recall coverage |
| **Fusion method** | LanceDB internal (black box) | ❌ No custom RRF tuning |
| **Limits** | hybrid_limit=30, code_limit=15, relation_limit=10, rerank_limit=40 | ⚠️ Fixed, not adaptive |

**Key files:** `store.py:94-113`, `retrieval.py:43-88`

**Data Flow:**
```
Query → Intent Classify → Embed Query
       ↓
Branch 1: Concept FTS (store.search_concepts)
Branch 2: Hybrid FTS+dense_vector (store.search_hybrid)  
Branch 3: Code vector (store.search_code) [CODE intent only]
       ↓
Accumulate candidates with RRF-like scoring: 1/(60+rank)
       ↓
Expand via relations (chunk→concept, chunk→chunk neighbors)
       ↓
Rerank top 40 → Final top-K
```

**Weaknesses:**
- No **explicit RRF implementation** - relies on LanceDB internal
- No **branch weight tuning** - all branches scored equally (1/(60+rank))
- No **SPLADE sparse vectors** - FTS only, no learned sparse representations
- Fixed limits regardless of query complexity

**Recommendation:**
- Implement custom RRF fusion with configurable k parameter
- Add branch weight configuration (e.g., boost code_vector for CODE intent)
- Consider SPLADE/BM42 for better sparse matching

---

### 1.4 Reranking

**Status: ✅ STRONG - Cross-encoder with metadata integration**

| Aspect | Implementation | Best Practice |
|--------|---------------|---------------|
| **Model** | Cloudflare `bge-reranker-base` | ✅ Cross-encoder (correct approach) |
| **Input** | Title + metadata + summary + content[:2500] | ✅ Rich context for reranking |
| **Candidates** | Top 40 → reranked → final top-K | ✅ 10:1 retrieve:rerank ratio |
| **Bonus scoring** | +0.03 for matched concepts | ⚠️ Small boost, may be insufficient |

**Key files:** `rerankers.py:20-76`, `retrieval.py:66-73,132-137`

**Best Practice Reference (NirDiamant):**
> Retrieve `top_k = 20–50` from ANN, rerank to final `top_n = 3–8`. Cross-encoder should NEVER see full corpus.

**Current alignment:** ✅ Retrieves 40 candidates → reranks → returns 3 (configurable)

**Weaknesses:**
- No **multiple reranker options** - single Cloudflare model
- No **ColBERT late interaction** - alternative precision approach
- Fixed bonus (+0.03) - not tuned based on concept relevance

**Recommendation:**
- Add `BAAI/bge-reranker-v2-m3` as local alternative (100+ languages)
- Tune concept bonus based on eval results (may need larger boost)
- Consider Cohere/Jina reranker APIs as fallback options

---

### 1.5 Metadata Filtering

**Status: ✅ STRONG - Pre-retrieval SQL filtering**

| Aspect | Implementation | Best Practice |
|--------|---------------|---------------|
| **Pre-filter** | SQL WHERE clause before search | ✅ Never post-filter in Python |
| **Fields** | domain, subdomain, framework, language, vendor, source_kind | ✅ Rich taxonomy |
| **Topic filter** | Post-retrieval array intersection | ⚠️ Should be indexed |

**Key files:** `utils.py:26-39`, `store.py:101-103`

**Best Practice (Qdrant):**
> Index all fields you filter on; never do post-retrieval Python-side filtering on large candidate sets.

**Current alignment:** ✅ SQL filters indexed, ❌ Topics filtered post-retrieval

**Recommendation:**
- Add inverted index for `topics` field in LanceDB
- Consider multi-select topic filtering (OR logic currently)

---

### 1.6 Evaluation Framework

**Status: ⚠️ WEAK - Basic retrieval metrics only**

| Metric | Implementation | Best Practice (RAGAS) |
|--------|---------------|----------------------|
| **Hit@3, Hit@5** | ✅ Implemented | ✅ Retrieval quality |
| **MRR** | ✅ Implemented | ✅ Ranking quality |
| **Context Precision** | ✅ RAGAS IDBasedContextPrecision | ✅ Precision metric |
| **Context Recall** | ✅ RAGAS IDBasedContextRecall | ✅ Recall metric |
| **Faithfulness** | ❌ Always 0.0 | ⚠️ Not measured |
| **Answer Relevancy** | ❌ Always 0.0 | ⚠️ Not measured |

**Key files:** `evaluation.py:38-96`

**Weaknesses:**
- No **generation evaluation** - faithfulness/relevancy not computed
- No **continuous evaluation** pipeline
- No **A/B testing** framework
- No **failure analysis** beyond concept misses

**Recommendation:**
- Implement full RAGAS metrics with LLM-as-judge
- Add DeepEval for hallucination detection
- Create golden dataset with 50-200 Q&A pairs for continuous monitoring
- Add latency tracking (P50/P95)

---

## 2. Advanced Techniques Evaluation

### Decision Matrix

| Technique | Domain Fit | Latency Impact | Implementation Complexity | Recommendation |
|-----------|-----------|----------------|--------------------------|----------------|
| **HyDE** | ❌ Low | +1-3s | Medium | **SKIP** |
| **CRAG** | ❌ Low | +0.5-1s | High | **SKIP** |
| **Agentic RAG** | ✅ High | Variable | Medium | **IMPLEMENT** |
| **Query Decomposition** | ✅ High | +1-2s | Medium | **OPTIONAL** |
| **Multi-query Retrieval** | ⚠️ Moderate | +1-2s | Low | **SKIP** |
| **Late Chunking** | ⚠️ Moderate | None (ingestion) | High | **OPTIONAL** |
| **ColBERT** | ⚠️ Moderate | +2-5s | Very High | **SKIP** |

---

### 2.1 HyDE (Hypothetical Document Embeddings)

**Assessment: SKIP**

**Rationale:**
- Your `code_vector` search with Voyage's `input_type="query"` already addresses query-document gap
- Code queries are typically technical and specific (less vocabulary mismatch than natural language)
- HyDE's hypothetical code generation adds +1-3s latency for diminishing returns
- Your concept expansion already provides vocabulary bridging

**Alternative: Your current dual-embedding strategy is superior for code search**

---

### 2.2 CRAG (Corrective RAG)

**Assessment: SKIP**

**Rationale:**
- Your corpus is **curated and high-trust** (not web-scale noise)
- Reranker already validates relevance
- Web search fallback is antithetical to curated cookbook mission
- Adds complexity without benefit for curated content

**Alternative: Your reranker + concept matching already validates relevance**

---

### 2.3 Agentic RAG

**Assessment: IMPLEMENT - Top priority**

**Why it fits:**
1. Your MCP tools are **already agent-ready**:
   - `search_examples` → retrieval tool
   - `browse_taxonomy` → navigation tool
   - `get_chunk` → inspection tool
   - `explain_search` → reasoning tool

2. Multi-step research is common in code cookbooks:
   - "Find LanceDB examples, then compare with Chroma patterns"
   - "Show me React hooks, then find TypeScript equivalents"
   - "What's the difference between domain/subdomain taxonomy?"

3. Your relation graph enables multi-hop exploration

**Implementation approach:**
```python
class CodeResearchAgent:
    def research(self, query: str):
        # 1. Initial search
        results = self.search_examples(query)
        
        # 2. Browse taxonomy for context
        domains = self.browse_taxonomy()
        
        # 3. Inspect top results
        chunks = [self.get_chunk(r.chunk_id) for r in results[:3]]
        
        # 4. Explain matching
        why = self.explain_search(query)
        
        # 5. Refine if needed (multi-hop)
        if needs_refinement(results):
            refined = self.search_examples(refined_query)
            results = merge_and_rerank(results, refined)
        
        return format_research_response(results, domains, why, chunks)
```

**Latency:** Simple queries: +0s (direct path); Complex queries: +5-15s (multi-hop)

**Reference:** `NirDiamant/RAG_Techniques/all_rag_techniques/Agentic_RAG.ipynb`

---

### 2.4 Query Decomposition

**Assessment: OPTIONAL - Smart routing required**

**When useful:**
- Multi-intent queries: "How do I implement FastAPI with Pydantic validation?"
- Complex questions requiring synthesis from multiple domains
- Queries with "and/or/with" patterns

**Implementation:**
- Heuristic routing: Only decompose if query >20 tokens or contains conjunctions
- LLM generates 2-4 focused sub-queries
- Use existing `_accumulate` for fusion

**Latency:** +1-2s for LLM decomposition; skip for simple queries

---

### 2.5 Multi-query Retrieval

**Assessment: SKIP**

**Rationale:**
- Your multi-branch retrieval already provides strong recall:
  - Hybrid FTS+vector
  - Code vector
  - Concept expansion
  - Relation expansion
- Adding paraphrase generation is redundant
- Current architecture handles terminology mismatches via concept graph

---

### 2.6 Late Chunking (Jina)

**Assessment: OPTIONAL - Consider for long-form docs**

**When useful:**
- Long documentation files (>5K tokens)
- Multi-section tutorials
- Architecture guides with interconnected concepts

**Why consider:**
- Preserves full-document context in embeddings
- Better semantic coherence across chunk boundaries

**Implementation cost:**
- Requires re-indexing entire corpus
- Modify ingestion pipeline (embed full docs, then chunk)
- LanceDB schema changes

**Recommendation:** Evaluate after measuring recall on long documents

---

### 2.7 ColBERT Late Interaction

**Assessment: SKIP**

**Rationale:**
- Your FTS + dense_vector + code_vector + reranking stack is sufficient
- LanceDB doesn't natively support late interaction
- Implementation cost (custom scoring, token embeddings) outweighs benefits
- FTS already handles exact symbol matching

---

## 3. Benchmarking Against Industry Best Practices

### RAG Pipeline Tiers (from Advanced RAG Skill)

| Tier | Description | Current Status |
|------|-------------|----------------|
| **Tier 0: Naive** | chunk → embed → top-k → LLM | ❌ Not implemented (better) |
| **Tier 1: Retrieval-Enhanced** | + hybrid search + metadata filters | ✅ Implemented |
| **Tier 2: Query-Enhanced** | + query rewriting / HyDE / decomposition | ❌ Not implemented |
| **Tier 3: Validation-Enhanced** | + CRAG / self-RAG / relevance grading | ⚠️ Partial (reranker grades) |
| **Tier 4: Agentic RAG** | + tool use, multi-hop, iterative | ❌ Not implemented (recommended) |

**Current: Tier 1.5** - Strong retrieval, missing query enhancement

---

### Vector DB Selection Alignment

| Feature | LanceDB (current) | Best Practice | Alignment |
|---------|-------------------|---------------|-----------|
| Hybrid search | ✅ FTS + vector | ✅ Recommended | ✅ |
| Sparse vectors | ⚠️ FTS only | SPLADE/BM42 | ⚠️ |
| Reranking | ✅ Built-in | Cross-encoder | ✅ |
| Metadata filters | ✅ SQL WHERE | Indexed filters | ✅ |
| ColBERT | ❌ No support | Optional | N/A |

**LanceDB is appropriate for embedded/local deployment with zero infra**

---

### Reranking Best Practices (NVIDIA/LanceDB Blueprint)

| Best Practice | Current Implementation | Gap |
|---------------|------------------------|-----|
| Cross-encoder model | ✅ bge-reranker-base | ✅ |
| Retrieve wide, rerank narrow | ✅ 40→3 (13:1 ratio) | ✅ |
| Multiple reranker options | ❌ Cloudflare only | Add local fallback |
| Configurable weights | ❌ Fixed boost | Add tuning |
| Metadata in rerank input | ✅ title+metadata+summary | ✅ |

---

## 4. Recommended Implementation Roadmap

### Phase 1: Foundation Strengthening (Week 1-2)

**Priority: HIGH**

| Task | Impact | Effort | File |
|------|--------|--------|------|
| Implement full RAGAS metrics | High | Medium | `evaluation.py` |
| Add topic field index | Medium | Low | `store.py` |
| Create golden eval dataset | High | Medium | `evals/` |
| Add latency tracking | Medium | Low | `retrieval.py` |

---

### Phase 2: Query Enhancement (Week 3-4)

**Priority: MEDIUM**

| Task | Impact | Effort | File |
|------|--------|--------|------|
| Custom RRF fusion | Medium | Medium | `retrieval.py` |
| Branch weight tuning | Medium | Low | `config.py` |
| Query decomposition (optional) | Medium | Medium | New: `query_transform.py` |
| Intent-based limit adjustment | Low | Low | `retrieval.py` |

---

### Phase 3: Agentic Layer (Week 5-6)

**Priority: HIGH**

| Task | Impact | Effort | File |
|------|--------|--------|------|
| Design agent orchestrator | High | Medium | New: `agent.py` |
| Implement multi-hop research | High | Medium | `agent.py` |
| Add tool definitions | Medium | Low | MCP prompts |
| Create agent eval dataset | Medium | Medium | `evals/agent_gold.json` |

---

### Phase 4: Optional Enhancements (Future)

| Task | Impact | Effort | Trigger |
|------|--------|--------|---------|
| Late chunking | Medium | High | Long docs >5K tokens |
| Hierarchical chunking | Medium | Medium | Recall issues on tutorials |
| SPLADE sparse vectors | Low | High | FTS precision issues |
| HNSW tuning | Low | Low | Scale >100K chunks |

---

## 5. Code Implementation References

### LanceDB Patterns (from vectordb-recipes)

**HyDE Notebook:** `lancedb/vectordb-recipes/examples/Advance-RAG-with-HyDE/main.ipynb`  
**Reranking:** `lancedb/vectordb-recipes/examples/nvidia-rag-blueprint-lancedb/lancedb_vdb.py`

**Key patterns:**
```python
# LanceDB reranker options (from NVIDIA blueprint)
if self.reranker_name == "rrf":
    return RRFReranker()
if self.reranker_name == "mrr":
    return MRRReranker(weight_vector=0.65, weight_fts=0.35)
if self.reranker_name == "cross-encoder":
    return CrossEncoderReranker(model_name="cross-encoder/ms-marco-MiniLM-L-6-v2")
```

### NirDiamant Techniques

**Reranking:** `NirDiamant/RAG_Techniques/all_rag_techniques/reranking.ipynb`  
**CRAG:** `NirDiamant/RAG_Techniques/all_rag_techniques/crag.ipynb`  
**Agentic RAG:** `NirDiamant/RAG_Techniques/all_rag_techniques/Agentic_RAG.ipynb`

---

## 6. Summary Recommendations

### Keep (Already Strong)
- ✅ AST-based semantic chunking
- ✅ Voyage code-specific embeddings (dual vectors)
- ✅ Hybrid search (FTS + vector)
- ✅ Cross-encoder reranking
- ✅ Pre-retrieval metadata filtering
- ✅ Concept/relation expansion

### Improve (Foundation)
1. **Complete evaluation metrics** - Faithfulness, answer_relevancy via RAGAS
2. **Index topics field** - Move from post-filter to pre-filter
3. **Add latency monitoring** - P50/P95 tracking
4. **Create golden eval dataset** - 50-200 Q&A pairs

### Add (Query Enhancement)
1. **Custom RRF fusion** - Configurable k parameter, branch weights
2. **Query decomposition** - Smart routing for complex multi-intent queries
3. **Intent-based limit tuning** - Adaptive candidate limits

### Implement (High Impact)
1. **Agentic RAG** - Wrap MCP tools in orchestrator for multi-step research

### Skip (Not Worth It)
- HyDE (latency > benefit for code search)
- CRAG (curated corpus already high-trust)
- Multi-query (multi-branch already covers recall)
- ColBERT (FTS + reranking sufficient)

---

## Appendix: Key Files Reference

| Component | File | Key Functions |
|-----------|------|---------------|
| Service orchestration | `service.py` | `CodeRAGService`, `search_examples`, `run_eval` |
| Retrieval pipeline | `retrieval.py` | `Retriever.search`, `classify_query`, `_accumulate` |
| Database operations | `store.py` | `search_hybrid`, `search_code`, `search_concepts` |
| Embeddings | `embeddings.py` | `VoyageEmbeddingProvider`, `embed_texts`, `embed_query` |
| Reranking | `rerankers.py` | `CloudflareReranker`, `score` |
| Chunking | `chunking.py` | `ast_chunk_code`, `build_document` |
| Evaluation | `evaluation.py` | `RagEvaluator`, `run`, `EvalSummary` |
| Configuration | `config.py` | `Settings`, all tunable parameters |
| Catalog ingestion | `catalog.py` | `CatalogBuilder`, `rebuild_from_manifest` |

---

**Report generated by Claude Code with subagent analysis**  
**References:** NirDiamant/RAG_Techniques, lancedb/vectordb-recipes, athina-ai/rag-cookbooks, Qdrant docs