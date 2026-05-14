# FastMCP Implementation Code Review

**Project:** codeRAG MCP  
**Reviewer:** FastMCP Architect Analysis  
**Date:** 2026-04-22  
**Sources:** FastMCP official docs, GitHub examples, DeepWiki analysis

---

## Executive Summary

The codeRAG MCP implementation demonstrates solid foundational FastMCP usage with proper async patterns, rich type annotations, and Context integration. However, it misses several **high-value features** that FastMCP provides for production readiness and user experience:

| Category | Current State | Gap Severity |
|----------|--------------|--------------|
| Background Tasks | ❌ Not implemented | **HIGH** |
| Error Handling | ❌ No middleware/masking | **HIGH** |
| Tool Annotations | ❌ Missing | **HIGH** |
| Context Injection | ⚠️ Legacy pattern | **MEDIUM** |
| Prompts | ❌ Not defined | **MEDIUM** |
| Dependency Injection | ⚠️ Manual service pattern | **MEDIUM** |
| Telemetry | ❌ Not enabled | **LOW** |
| Elicitation | ❌ Not used | **LOW** |

---

## 1. Current Implementation Analysis

### What's Working Well ✅

**server.py (lines 31-113):**
- ✅ Correct `@mcp.tool` decorator usage
- ✅ Rich schemas with `Annotated[type, Field(description=...)]`
- ✅ Async tools for I/O-bound operations
- ✅ Context logging via `ctx.info()`
- ✅ Server instructions in constructor

**config.py:**
- ✅ Clean dataclass-based settings
- ✅ Environment variable loading

**service.py:**
- ✅ Well-organized service layer
- ✅ Separation of concerns (store, embedder, reranker, retriever)

### Anti-Patterns Detected ⚠️

#### 1. Context Injection Pattern (server.py:32)
```python
# Current (legacy pattern):
async def search_examples(ctx: Context, query: str, ...) -> list[dict]:

# Recommended (v2.14+):
async def search_examples(
    query: str,
    ctx: Context = CurrentContext(),  # Explicit injection
) -> list[dict]:
```

**Why:** CurrentContext() is the preferred pattern for v2.14+. It makes dependency injection explicit and consistent with other injectables like `Progress`, `CurrentFastMCP()`. The parameter is automatically excluded from MCP schema.

#### 2. Service Instantiation at Module Level (server.py:26)
```python
# Current:
active_service = service or CodeRAGService(SETTINGS)

# Better (Dependency Injection):
@mcp.tool
async def search_examples(
    query: str,
    service: CodeRAGService = Depends(get_service),
) -> list[dict]:
```

**Why:** Deferred instantiation, testability, and schema cleanliness.

#### 3. No Error Masking (server.py:29)
```python
# Current:
mcp = FastMCP(SETTINGS.server_name, instructions=SERVER_INSTRUCTIONS)

# Recommended:
mcp = FastMCP(
    SETTINGS.server_name,
    instructions=SERVER_INSTRUCTIONS,
    mask_error_details=True,  # Hide internals from clients
)
```

---

## 2. High-Value Improvements

### 2.1 Background Tasks for Ingestion (HIGH PRIORITY)

**Opportunity:** The ingestion operations (`ingest_manifest`, `rebuild_catalog`, `build_relations`) are long-running HTTP operations that currently block MCP clients. Background tasks would transform this experience.

**Implementation Pattern:**
```python
from fastmcp.dependencies import Progress
from fastmcp.utilities.tasks import TaskConfig

@mcp.tool(task=True)  # or TaskConfig(mode="optional")
async def ingest_manifest(
    manifest_url: str,
    progress: Progress = Progress(),
    ctx: Context = CurrentContext(),
) -> str:
    """Ingest sources from manifest URL (runs as background task)."""
    
    await progress.set_total(4)  # phases
    await ctx.info(f"Starting ingestion from {manifest_url}")
    
    # Phase 1: Fetch
    await progress.set_message("Fetching manifest...")
    manifest = await fetch_manifest(manifest_url)
    await progress.increment()
    
    # Phase 2: Parse
    await progress.set_message("Parsing sources...")
    sources = parse_sources(manifest)
    await progress.increment()
    
    # Phase 3: Ingest
    await progress.set_message(f"Ingesting {len(sources)} sources...")
    results = await service.ingest_sources(sources)
    await progress.increment()
    
    # Phase 4: Build relations
    await progress.set_message("Building relations...")
    await service.build_relations()
    await progress.increment()
    
    return f"Ingested {results.documents} documents, {results.chunks} chunks"

# Configuration for distributed workers:
# FASTMCP_DOCKET_URL=redis://localhost:6379
# Run workers: fastmcp tasks worker server.py
```

**Reference:** `examples/tasks/server.py` demonstrates this pattern with `slow_computation`.

**Benefits:**
- Non-blocking MCP client during ingestion
- Progress visible to client
- Distributed execution with Redis backend
- Survives server restarts (with Redis)

---

### 2.2 Middleware Stack (HIGH PRIORITY)

**Current:** No middleware configured.

**Recommended Production Stack:**
```python
from fastmcp.server.middleware.error_handling import ErrorHandlingMiddleware
from fastmcp.server.middleware.timing import TimingMiddleware
from fastmcp.server.middleware.logging import LoggingMiddleware

mcp = FastMCP(
    SETTINGS.server_name,
    instructions=SERVER_INSTRUCTIONS,
    mask_error_details=True,
)

# Order matters: error handler first, logging last
mcp.add_middleware(ErrorHandlingMiddleware())
mcp.add_middleware(TimingMiddleware())
mcp.add_middleware(LoggingMiddleware())
```

**Error Handling Pattern:**
```python
from fastmcp.exceptions import ToolError

@mcp.tool
async def get_chunk(chunk_id: str) -> dict:
    if not chunk_id.startswith("chunk_"):
        raise ToolError("Invalid chunk ID format. Must start with 'chunk_'")
    
    result = service.get_chunk(chunk_id)
    if result is None:
        raise ToolError(f"Chunk not found: {chunk_id}")
    
    return result
```

---

### 2.3 Tool Annotations (HIGH PRIORITY)

**Current:** No annotations on tools.

**Recommended:**
```python
@mcp.tool(
    annotations={
        "title": "Search Code Examples",
        "readOnlyHint": True,        # Only reads, no mutations
        "destructiveHint": False,    # Non-destructive
        "idempotentHint": True,      # Same query = same results
        "openWorldHint": False,      # Internal catalog only
    }
)
async def search_examples(query: str, ...) -> list[dict]:
    ...

@mcp.tool(
    annotations={
        "title": "Ingest Manifest",
        "readOnlyHint": False,       # Mutates catalog
        "destructiveHint": False,    # Adds data, not removes
        "idempotentHint": False,     # Multiple calls add duplicates
        "openWorldHint": True,       # Fetches external URLs
    }
)
async def ingest_manifest(manifest_url: str, ...) -> str:
    ...
```

---

## 3. Medium-Value Improvements

### 3.1 Prompts for Common Workflows

**Current:** No prompts defined.

**Recommended Prompts:**
```python
@mcp.prompt
def code_search_prompt(
    problem: str,
    language: str = "python",
    framework: str | None = None,
) -> str:
    """Generate a search query for solving a coding problem."""
    base = f"Find code examples that solve: {problem}. Focus on {language} implementations."
    if framework:
        base += f" Using {framework} framework."
    return base


@mcp.prompt
def framework_comparison_prompt(
    task: str,
    frameworks: list[str],
) -> list[Message]:
    """Compare implementations across frameworks."""
    return [
        Message(f"Compare how these frameworks implement '{task}':"),
        Message(f"Frameworks: {', '.join(frameworks)}"),
        Message("Show me code examples from each approach."),
    ]


@mcp.prompt
def indexing_guide_prompt() -> str:
    """Guide for properly indexing sources."""
    return """
When adding sources to the catalog:
1. Use appropriate domain labels (e.g., 'ai-ml', 'web-dev')
2. Specify framework when known (e.g., 'pydantic-ai', 'react')
3. Include relevant topics as tags
4. Prefer documentation and cookbooks for learning content
"""
```

**Reference:** `examples/echo.py` shows minimal prompt pattern.

---

### 3.2 Dependency Injection Pattern

**Refactor service.py integration:**
```python
# common.py (new file for DI)
from fastmcp.dependencies import Depends

def get_settings() -> Settings:
    return Settings()

def get_service(settings: Settings = Depends(get_settings)) -> CodeRAGService:
    return CodeRAGService(settings)

# server.py
from .common import get_service, get_settings

@mcp.tool
async def search_examples(
    query: str,
    service: CodeRAGService = Depends(get_service),
    ctx: Context = CurrentContext(),
) -> list[dict]:
    # service injected automatically, not in schema
    await ctx.info(f"Searching: {query}")
    return service.search_examples(query)
```

---

### 3.3 Extended Resources

**Current:** Only `coderag://config`

**Recommended Additions:**
```python
@mcp.resource("coderag://stats")
def get_stats() -> str:
    """Database statistics."""
    return json.dumps(service.stats())

@mcp.resource("coderag://taxonomy")
def get_taxonomy() -> str:
    """Full taxonomy tree."""
    return json.dumps(service.browse_taxonomy())

@mcp.resource("coderag://taxonomy/{domain}")
def get_domain_taxonomy(domain: str) -> str:
    """Domain-specific taxonomy."""
    return json.dumps(service.browse_taxonomy(domain=domain))

@mcp.resource("coderag://document/{document_id}")
def get_document_resource(document_id: str) -> str:
    """Document by ID."""
    doc = service.get_document(document_id)
    return json.dumps(doc) if doc else '{"error": "not found"}'
```

---

## 4. Lower-Value Enhancements

### 4.1 Telemetry (OpenTelemetry)

**Zero-configuration enable:**
```bash
pip install opentelemetry-distro opentelemetry-exporter-otlp
opentelemetry-bootstrap -a install

# Run with tracing:
opentelemetry-instrument \
  --service_name coderag-mcp \
  --exporter_otlp_endpoint http://localhost:4317 \
  fastmcp run server.py
```

**Or programmatic (before FastMCP import):**
```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

provider = TracerProvider()
processor = BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4317"))
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)
```

---

### 4.2 Elicitation for Interactive Queries

**For ambiguous search results:**
```python
@mcp.tool
async def interactive_search(
    query: str,
    ctx: Context = CurrentContext(),
) -> list[dict]:
    """Search with interactive refinement."""
    
    results = await service.search_examples(query)
    
    if len(results) > 50:
        from dataclasses import dataclass
        
        @dataclass
        class RefinementChoice:
            limit: int
            domain: str | None
        
        choice = await ctx.elicit(
            f"Found {len(results)} results. Refine?",
            response_type=RefinementChoice,
        )
        
        if choice.action == "accept":
            filters = SearchFilters(domain=choice.data.domain)
            results = await service.search_examples(
                query, filters=filters, limit=choice.data.limit
            )
    
    return results
```

**Reference:** `examples/elicitation.py`

---

### 4.3 Pagination Configuration

**If catalog grows large:**
```python
mcp = FastMCP(
    SETTINGS.server_name,
    instructions=SERVER_INSTRUCTIONS,
    list_page_size=50,  # Max items per page
)
```

---

## 5. Gap Analysis Summary

| Feature | FastMCP Docs | codeRAG Status | Priority |
|---------|-------------|---------------|----------|
| Tools | ✅ Covered | ✅ Implemented | - |
| Resources | ✅ Covered | ⚠️ 1 resource | MEDIUM |
| Prompts | ✅ Covered | ❌ Missing | MEDIUM |
| Context | ✅ Covered | ⚠️ Legacy pattern | MEDIUM |
| Dependency Injection | ✅ Covered | ❌ Manual DI | MEDIUM |
| Middleware | ✅ Covered | ❌ Missing | HIGH |
| Telemetry | ✅ Covered | ❌ Missing | LOW |
| Background Tasks | ✅ Covered | ❌ Missing | HIGH |
| Elicitation | ✅ Covered | ❌ Missing | LOW |
| Pagination | ✅ Covered | ❌ Not configured | LOW |
| Tool Annotations | ✅ Covered | ❌ Missing | HIGH |
| Error Masking | ✅ Covered | ❌ Missing | HIGH |
| Tags | ✅ Covered | ❌ Missing | MEDIUM |

---

## 6. Implementation Roadmap

### Phase 1: Production Readiness (Week 1)
1. Add `ErrorHandlingMiddleware` and `mask_error_details=True`
2. Add tool annotations to all 5 tools
3. Update Context injection to `CurrentContext()` pattern
4. Add `ToolError` for proper error responses

### Phase 2: User Experience (Week 2)
5. Implement background tasks for `ingest_manifest`
6. Add 2-3 prompts for common workflows
7. Add `coderag://stats` and `coderag://taxonomy` resources

### Phase 3: Architecture (Week 3)
8. Refactor to dependency injection pattern
9. Add telemetry configuration (optional)
10. Configure pagination if needed

---

## 7. Code Examples from FastMCP

### Minimal Server Pattern (echo.py)
```python
from fastmcp import FastMCP

mcp = FastMCP("Echo Server")

@mcp.tool
def echo_tool(text: str) -> str:
    """Echo the input text"""
    return text

@mcp.resource("echo://static")
def echo_resource() -> str:
    return "Echo!"

@mcp.resource("echo://{text}")
def echo_template(text: str) -> str:
    return f"Echo: {text}"

@mcp.prompt("echo")
def echo_prompt(text: str) -> str:
    return text
```

### Background Task Pattern (tasks/server.py)
```python
from fastmcp import FastMCP
from fastmcp.dependencies import Progress

mcp = FastMCP("Tasks Example")

@mcp.tool(task=True)
async def slow_computation(
    duration: int,
    progress: Progress = Progress(),
) -> str:
    await progress.set_total(duration)
    
    for i in range(duration):
        await asyncio.sleep(1)
        await progress.increment()
        await progress.set_message(f"Working... {i+1}/{duration}s")
    
    return f"Completed in {duration} seconds!"
```

### Elicitation Pattern (elicitation.py)
```python
from fastmcp import Context, FastMCP

mcp = FastMCP("Elicitation Demo")

@mcp.tool
async def greet(ctx: Context) -> str:
    result = await ctx.elicit("What is your name?", response_type=str)
    
    if result.action == "accept":
        return f"Hello, {result.data}!"
    return "Maybe next time!"
```

---

## 8. References

- **Tools:** https://gofastmcp.com/servers/tools.md
- **Resources:** https://gofastmcp.com/servers/resources.md
- **Prompts:** https://gofastmcp.com/servers/prompts.md
- **Context:** https://gofastmcp.com/servers/context.md
- **Middleware:** https://gofastmcp.com/servers/middleware.md
- **Tasks:** https://gofastmcp.com/servers/tasks.md
- **Dependency Injection:** https://gofastmcp.com/servers/dependency-injection.md
- **Telemetry:** https://gofastmcp.com/servers/telemetry.md
- **Settings:** https://gofastmcp.com/more/settings.md
- **GitHub Examples:** https://github.com/PrefectHQ/fastmcp/tree/main/examples

---

**End of Review**