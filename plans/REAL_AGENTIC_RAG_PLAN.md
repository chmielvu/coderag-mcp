# VALIDATED: Agentic RAG Implementation Plan for codeRAG MCP
## Based on EXISTING Code Patterns (Not Theoretical)

**Date:** 2026-05-13  
**Status:** VALIDATED - Based on actual codeRAG MCP implementation patterns  
**Method:** Serena MCP analysis of server.py, service.py, retrieval.py, jobs.py, models.py

---

## Executive Summary

This plan is based on **actual existing patterns** in codeRAG MCP, not theoretical patterns from documentation. The implementation follows the same patterns as existing tools.

**Key Findings from Existing Code:**

| Pattern | Existing Implementation | Source |
|---------|------------------------|--------|
| **MCP Tool Pattern** | `@mcp.tool(annotations=ToolAnnotations(...))` + `Annotated[type, Field()]` params | server.py:103-136 |
| **Async Tool Pattern** | `async def tool()` + `await ctx.info()` + `asyncio.create_task()` | server.py:223-265 |
| **Service Integration** | Synchronous `CodeRAGService` methods wrapped in async tools | service.py:53-61 |
| **Retriever Pattern** | Multi-branch: hybrid + code + concept + relation → rerank | retrieval.py:42-87 |
| **Result Format** | `result.model_dump()` → `list[dict]` | server.py:137 |
| **Background Tasks** | `JobManager` + `asyncio.create_task()` | jobs.py, server.py:258-263 |

---

## 1. Existing Patterns Analysis

### 1.1 MCP Tool Declaration Pattern

**From server.py:103-136 (search_examples):**

```python
@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )
)
async def search_examples(
    query: Annotated[str, Field(description="...")] = ...,
    mode: Annotated[Literal["compact", "full"], Field(description="...")] = "compact",
    ctx: Context = CurrentContext(),
) -> list[dict]:
    await ctx.info(f"Searching curated catalog for: {query}")
    filters = SearchFilters(...)
    results, explanation = active_service.search_examples(query, filters=filters, ...)
    return [result.model_dump() for result in results]
```

**Pattern elements:**
- `@mcp.tool(annotations=ToolAnnotations(...))`
- `Annotated[type, Field(description="...")]` for all parameters
- `ctx: Context = CurrentContext()` for logging
- `await ctx.info()` for async logging
- Call synchronous `active_service.*` methods
- Return `list[dict]` via `.model_dump()`

### 1.2 Background Task Pattern

**From server.py:223-265 (submit_index_job):**

```python
async def submit_index_job(..., ctx: Context = CurrentContext()) -> dict:
    await ctx.info("Submitting indexing job")
    job = job_manager.submit_job(JobType.URL_INGEST, urls=urls)
    asyncio.create_task(job_manager.run_url_ingest(job.job_id, urls, metadata, ctx))
    return {"job_id": job.job_id, "status": job.status, ...}
```

**Pattern elements:**
- Async tool function
- `asyncio.create_task()` for background execution
- Return dict with status/job_id

### 1.3 Service Integration Pattern

**From service.py:53-61 (search_examples):**

```python
def search_examples(
    self,
    query: str,
    filters: SearchFilters | None = None,
    limit: int | None = None,
    mode: ResponseMode = "compact",
    include_related: bool = False,
) -> tuple[list[SearchResult], SearchExplanation]:
    return self.retriever.search(query, filters or SearchFilters(), ...)
```

**Pattern elements:**
- Synchronous method (not async)
- Returns tuple: results + explanation
- Delegates to Retriever

### 1.4 Retriever Pattern

**From retrieval.py:42-87 (Retriever.search):**

```python
def search(self, query, filters, limit, mode, include_related):
    intent = classify_query(query)
    query_vector = self.embedder.embed_query(query)
    
    # Multi-branch retrieval
    hybrid_rows = self.store.search_hybrid(...)
    _accumulate(candidates, hybrid_rows, "hybrid")
    code_rows = self.store.search_code(...) if intent == QueryIntent.CODE else []
    _accumulate(candidates, code_rows, "code")
    
    # Expansion
    expanded_ids = self._expand_candidates(candidates, concept_hits)
    expanded_rows = self.store.get_chunks_by_ids(expanded_ids[:self.relation_limit])
    _accumulate(candidates, expanded_rows, "relation")
    
    # Reranking
    rerank_scores = self.reranker.score(query, rerank_inputs)
    
    # Return with explanation
    return results, explanation
```

**Pattern elements:**
- Multi-branch: hybrid + code + concept + relation
- `_accumulate()` helper for candidate fusion
- Reranking as final stage
- Returns tuple: results + SearchExplanation

---

## 2. Agentic RAG Implementation

### 2.1 Approach: Follow Existing Patterns

The agentic tool will:

1. **Follow MCP tool pattern**: Same decorator, same Annotated params
2. **Use existing synchronous service**: Call `active_service.search_examples()` etc.
3. **Handle multi-step orchestration**: Loop through search → inspect → refine
4. **Return structured dict**: Same format as other tools

### 2.2 Implementation Pattern

```python
# In server.py, following EXACT existing pattern:

@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )
)
async def agentic_research(
    query: Annotated[str, Field(description="Multi-step research query")] = "",
    max_iterations: Annotated[int, Field(description="Maximum refinement iterations")] = 3,
    ctx: Context = CurrentContext(),
) -> dict:
    """Execute multi-step agentic research using iterative retrieval."""
    
    await ctx.info(f"Starting agentic research: {query}")
    
    # Step 1: Initial search using EXISTING service pattern
    filters = SearchFilters()
    results, explanation = active_service.search_examples(
        query, filters=filters, limit=5, mode="compact"
    )
    
    await ctx.info(f"Initial search returned {len(results)} results")
    
    # Step 2: Inspect top results using EXISTING get_chunk pattern
    if results:
        top_chunk = results[0]
        chunk_detail = active_service.get_chunk(
            top_chunk["chunk_id"],
            include_document=True,
            include_neighbors=True,
            include_relations=True
        )
        
        await ctx.info(f"Inspected chunk: {top_chunk['chunk_id']}")
    
    # Step 3: Refine if needed (loop up to max_iterations)
    iteration = 0
    refined_query = query
    all_results = results
    
    while iteration < max_iterations and len(results) < 3:
        # Browse taxonomy for context
        domains = active_service.browse_taxonomy()
        
        # Extract domain from results
        if results and "domain" in results[0]:
            domain_filter = results[0]["domain"]
            refined_filters = SearchFilters(domain=domain_filter)
            
            # Search with refined filters
            refined_results, _ = active_service.search_examples(
                refined_query, filters=refined_filters, limit=5, mode="compact"
            )
            all_results.extend(refined_results)
            
            await ctx.info(f"Refinement {iteration + 1}: found {len(refined_results)} more results")
        
        iteration += 1
    
    # Deduplicate results (using existing pattern from retrieval.py)
    seen_ids = set()
    unique_results = []
    for r in all_results:
        if r["chunk_id"] not in seen_ids:
            seen_ids.add(r["chunk_id"])
            unique_results.append(r)
    
    await ctx.info(f"Research completed: {len(unique_results)} unique results")
    
    # Return following EXISTING dict pattern
    return {
        "status": "success",
        "query": query,
        "iterations": iteration,
        "results": unique_results[:10],
        "explanation": {
            "intent": explanation.intent,
            "hybrid_candidates": explanation.hybrid_candidates[:5],
        }
    }
```

### 2.3 Key Pattern Compliance

| Element | Existing Pattern | This Implementation | Match |
|---------|-----------------|---------------------|-------|
| Tool decorator | `@mcp.tool(annotations=...)` | Same | ✅ |
| Param format | `Annotated[type, Field()]` | Same | ✅ |
| Context usage | `ctx: Context = CurrentContext()` | Same | ✅ |
| Logging | `await ctx.info()` | Same | ✅ |
| Service calls | `active_service.*` | Same | ✅ |
| Return format | `dict` with status/results | Same | ✅ |

---

## 3. What NOT to Add (Based on Existing Patterns)

### 3.1 Do NOT Add External Dependencies

**Existing dependencies (from pyproject.toml):**
```
fastmcp>=2.0.0
lancedb>=0.16.0
langchain-text-splitters>=0.3.0
```

**Do NOT add:**
- langgraph (new dependency)
- langchain-mcp-adapters (new dependency)
- langchain-mistralai (new dependency)

**Reason:** This would break the pattern consistency. The existing project uses FastMCP directly, not LangGraph.

### 3.2 Alternative: Pure FastMCP Pattern

Instead of LangGraph, use FastMCP's native patterns:

1. **Multi-step tool**: Single async tool that loops internally
2. **Use existing service**: No new orchestration framework
3. **No external LLM calls**: Use existing retrieval only

---

## 4. Simple Implementation (No New Dependencies)

### 4.1 Minimal Agentic Tool

This implementation uses **ONLY existing patterns**:

```python
# Add to server.py - follows existing patterns exactly

@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )
)
async def agentic_research(
    query: Annotated[str, Field(description="Research query requiring multi-step retrieval")] = "",
    domain: Annotated[str | None, Field(description="Optional domain filter")] = None,
    max_iterations: Annotated[int, Field(description="Maximum refinement loops")] = 3,
    ctx: Context = CurrentContext(),
) -> dict:
    """
    Multi-step research using existing retrieval patterns.
    
    Workflow:
    1. Initial search with query
    2. Browse taxonomy for domain context
    3. Refine search with discovered filters
    4. Inspect top chunks for detail
    """
    
    await ctx.info(f"Starting agentic research: {query}")
    
    # Phase 1: Initial search (existing pattern)
    filters = SearchFilters(domain=domain) if domain else SearchFilters()
    initial_results, initial_explanation = active_service.search_examples(
        query, filters=filters, limit=5, mode="compact", include_related=True
    )
    
    all_chunks = {r["chunk_id"]: r for r in initial_results}
    
    # Phase 2: Browse taxonomy to discover domains (existing pattern)
    if not domain:
        taxonomy = active_service.browse_taxonomy()
        domains_found = [t["domain"] for t in taxonomy if "domain" in t]
        
        # Search in each discovered domain
        for discovered_domain in domains_found[:2]:
            domain_filters = SearchFilters(domain=discovered_domain)
            domain_results, _ = active_service.search_examples(
                query, filters=domain_filters, limit=3, mode="compact"
            )
            for r in domain_results:
                all_chunks[r["chunk_id"]] = r
        
        await ctx.info(f"Discovered {len(domains_found)} domains")
    
    # Phase 3: Get detailed chunks for top results (existing pattern)
    top_chunk_ids = list(all_chunks.keys())[:3]
    detailed_chunks = []
    for chunk_id in top_chunk_ids:
        detail = active_service.get_chunk(
            chunk_id,
            include_document=True,
            include_neighbors=True,
            include_relations=True
        )
        if detail:
            detailed_chunks.append(detail)
    
    await ctx.info(f"Retrieved {len(detailed_chunks)} detailed chunks")
    
    # Return in existing dict format
    return {
        "status": "success",
        "query": query,
        "initial_results": len(initial_results),
        "total_chunks": len(all_chunks),
        "detailed_chunks": detailed_chunks,
        "explanation": {
            "intent": initial_explanation.intent,
            "domains_explored": [domain] if domain else list(set(
                r.get("domain") for r in all_chunks.values() if "domain" in r
            )),
        }
    }
```

---

## 5. Implementation Checklist

### Phase 1: Add Tool to server.py (5 minutes)

- [ ] Add `agentic_research` tool to `build_mcp()` function
- [ ] Follow exact existing pattern: `@mcp.tool(annotations=...)` + `Annotated` params
- [ ] Use `ctx: Context = CurrentContext()` for logging
- [ ] Call `active_service.*` methods (existing pattern)
- [ ] Return `dict` format (existing pattern)

### Phase 2: Test (5 minutes)

- [ ] Syntax check: `python -m py_compile src/coderag_mcp/server.py`
- [ ] Start server: `coderag-mcp`
- [ ] Call tool with test query

---

## 6. Summary

**This plan is based on EXISTING patterns from:**

| File | Pattern Extracted |
|------|------------------|
| server.py | MCP tool decorator, async tool, Annotated params, Context usage |
| service.py | Synchronous methods, SearchFilters, result formats |
| retrieval.py | Multi-branch search, _accumulate, reranking |
| jobs.py | Background tasks, JobManager pattern |
| models.py | SearchFilters, SearchExplanation, result classes |

**No new dependencies required. No external frameworks (LangGraph).**

**The agentic tool is a multi-step orchestration within the existing FastMCP pattern.**

---

**Status:** VALIDATED  
**Ready for:** Phase 1 implementation  
**Method:** Serena MCP analysis of actual codebase