from __future__ import annotations

import asyncio
import logging
from typing import Annotated, Literal

from fastmcp import Context
from fastmcp.dependencies import CurrentContext
from mcp.types import ToolAnnotations
from pydantic import Field

from .config import SETTINGS
from .jobs import JobManager
from .middleware import ObservabilityMiddleware
from .models import JobType, SearchFilters
from .observability import get_observability_store, setup_observability
from .prompts import (
    analyze_chunk_context,
    compare_framework_implementations,
    discover_catalog_capabilities,
    guide_indexing_workflow,
    search_code_examples,
)
from .service import CodeRAGService
from .storage import build_session_store

logger = logging.getLogger(__name__)

SERVER_INSTRUCTIONS = """Use this MCP for retrieval and content inspection inside the curated code catalog.

## Available Tools

| Tool | Purpose | Key Parameters |
|------|---------|----------------|
| search_examples | Find code/examples by query | query, filters (domain, framework, language), limit, mode |
| get_chunk | Retrieve chunk with context | chunk_id, include_document, include_neighbors, include_relations |
| get_document | Fetch full document metadata | document_id, include_chunks |
| browse_taxonomy | Discover available categories | domain, subdomain, topic filters |
| explain_search | Understand retrieval behavior | query, filters |
| submit_index_job | Add new content to catalog | manifest_path or urls with metadata |
| get_job_status | Check indexing progress | job_id |
| list_jobs | View all indexing jobs | status filter |
| cancel_job | Stop pending/running job | job_id |

## Available Resources

| Resource | Content |
|----------|---------|
| coderag://config | Server configuration (tables, dimensions) |
| coderag://stats | Document/chunk/concept/relation counts |
| coderag://metrics | Query performance metrics |
| coderag://logs | Recent query execution logs |
| coderag://jobs | Active indexing jobs list |

## Available Prompts

| Prompt | When to Use |
|--------|-------------|
| search_code_examples | Structured guide for effective searching |
| analyze_chunk_context | Deep dive into retrieved chunks |
| compare_framework_implementations | Compare patterns across frameworks |
| guide_indexing_workflow | Add new content to catalog |
| discover_catalog_capabilities | Explore what's available |

## Workflow Tips

1. **Discovery first**: Use `browse_taxonomy()` to understand available domains/topics
2. **Search with filters**: Narrow results with framework/language/domain filters
3. **Context expansion**: Use `get_chunk(include_relations=True)` for related patterns
4. **Job monitoring**: For batch indexing, poll `get_job_status(job_id)` for progress

## CLI for Admin Operations

For local operations (rebuild, schema inspection, bulk ingest), use the CLI:
```bash
coderag-mcp --help
coderag-mcp ingest-sources manifest.yaml
coderag-mcp stats
coderag-mcp inspect-schema
```
"""


def build_mcp(service: CodeRAGService | None = None):
    from fastmcp import FastMCP

    active_service = service or CodeRAGService(SETTINGS)
    job_manager = JobManager(active_service)
    # Skip self_check on startup - it blocks with HTTP requests
    # active_service.self_check()

    # Build session store for state persistence
    session_store = build_session_store()

    mcp = FastMCP(
        SETTINGS.server_name,
        instructions=SERVER_INSTRUCTIONS,
        session_state_store=session_store,  # Persistent session state
        middleware=[ObservabilityMiddleware()],  # Query logging and metrics
        mask_error_details=True,  # Production: hide internal error details
    )

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,  # Internal curated catalog only
        )
    )
    async def search_examples(
        query: Annotated[
            str, Field(description="Natural language or code-oriented retrieval query")
        ],
        mode: Annotated[
            Literal["compact", "full"],
            Field(description="compact or full response payload"),
        ] = "compact",
        domain: Annotated[
            str | None, Field(description="Optional domain filter")
        ] = None,
        subdomain: Annotated[
            str | None, Field(description="Optional subdomain filter")
        ] = None,
        topics: Annotated[
            list[str] | None, Field(description="Optional topic filters")
        ] = None,
        framework: Annotated[
            str | None, Field(description="Optional framework filter")
        ] = None,
        language: Annotated[
            str | None, Field(description="Optional language filter")
        ] = None,
        vendor: Annotated[
            str | None, Field(description="Optional vendor/source owner filter")
        ] = None,
        source_kind: Annotated[
            str | None, Field(description="Optional source kind filter")
        ] = None,
        include_related: Annotated[
            bool, Field(description="Include related chunk ids in results")
        ] = False,
        limit: Annotated[
            int, Field(description="Maximum number of ranked hits to return")
        ] = SETTINGS.top_k,
        ctx: Context = CurrentContext(),
    ) -> list[dict]:
        await ctx.info(f"Searching curated catalog for: {query}")
        filters = SearchFilters(
            domain=domain,
            subdomain=subdomain,
            topics=topics or [],
            framework=framework,
            language=language,
            vendor=vendor,
            source_kind=source_kind,
        )
        # Capture explanation for observability (previously discarded)
        results, explanation = active_service.search_examples(
            query,
            filters=filters,
            limit=limit,
            mode=mode,
            include_related=include_related,
        )
        return [result.model_dump() for result in results]

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def get_chunk(
        chunk_id: Annotated[
            str, Field(description="Chunk identifier from search_examples")
        ],
        include_document: Annotated[
            bool, Field(description="Include parent document metadata")
        ] = True,
        include_neighbors: Annotated[
            bool, Field(description="Include sibling chunk ids")
        ] = True,
        include_relations: Annotated[
            bool, Field(description="Include related chunk ids")
        ] = True,
        ctx: Context = CurrentContext(),
    ) -> dict | None:
        await ctx.info(f"Fetching chunk: {chunk_id}")
        return active_service.get_chunk(
            chunk_id,
            include_document=include_document,
            include_neighbors=include_neighbors,
            include_relations=include_relations,
        )

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def get_document(
        document_id: Annotated[str, Field(description="Document identifier")],
        include_chunks: Annotated[
            bool, Field(description="Include chunk payloads")
        ] = False,
        include_relations: Annotated[
            bool, Field(description="Include linked concept ids")
        ] = True,
        ctx: Context = CurrentContext(),
    ) -> dict | None:
        await ctx.info(f"Fetching document: {document_id}")
        return active_service.get_document(
            document_id,
            include_chunks=include_chunks,
            include_relations=include_relations,
        )

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def browse_taxonomy(
        domain: Annotated[
            str | None, Field(description="Optional domain filter")
        ] = None,
        subdomain: Annotated[
            str | None, Field(description="Optional subdomain filter")
        ] = None,
        topic: Annotated[str | None, Field(description="Optional topic filter")] = None,
        ctx: Context = CurrentContext(),
    ) -> list[dict]:
        await ctx.info("Browsing taxonomy")
        return active_service.browse_taxonomy(
            domain=domain, subdomain=subdomain, topic=topic
        )

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def explain_search(
        query: Annotated[str, Field(description="Query to explain")],
        limit: Annotated[
            int, Field(description="Maximum result count to inspect")
        ] = SETTINGS.top_k,
        domain: Annotated[
            str | None, Field(description="Optional domain filter")
        ] = None,
        subdomain: Annotated[
            str | None, Field(description="Optional subdomain filter")
        ] = None,
        topics: Annotated[
            list[str] | None, Field(description="Optional topic filters")
        ] = None,
        framework: Annotated[
            str | None, Field(description="Optional framework filter")
        ] = None,
        language: Annotated[
            str | None, Field(description="Optional language filter")
        ] = None,
        vendor: Annotated[
            str | None, Field(description="Optional vendor filter")
        ] = None,
        source_kind: Annotated[
            str | None, Field(description="Optional source kind filter")
        ] = None,
        ctx: Context = CurrentContext(),
    ) -> dict:
        await ctx.info(f"Explaining search for: {query}")
        filters = SearchFilters(
            domain=domain,
            subdomain=subdomain,
            topics=topics or [],
            framework=framework,
            language=language,
            vendor=vendor,
            source_kind=source_kind,
        )
        return active_service.explain_search(query, filters=filters, limit=limit)

    # Job management tools
    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=True,  # Fetches external URLs
        )
    )
    async def submit_index_job(
        manifest_path: Annotated[
            str | None, Field(description="Path or URL to YAML/JSON manifest")
        ] = None,
        urls: Annotated[
            list[str] | None, Field(description="List of URLs to ingest")
        ] = None,
        vendor: Annotated[str, Field(description="Vendor/source owner")] = "unknown",
        framework: Annotated[str, Field(description="Framework name")] = "unknown",
        language: Annotated[str, Field(description="Programming language")] = "python",
        domain: Annotated[str, Field(description="Domain category")] = "general",
        subdomain: Annotated[str, Field(description="Subdomain category")] = "general",
        topics: Annotated[list[str] | None, Field(description="Topic tags")] = None,
        source_kind: Annotated[
            str, Field(description="Source kind (docs, repo, cookbook)")
        ] = "docs",
        ctx: Context = CurrentContext(),
    ) -> dict:
        """Submit a background indexing job. Returns job_id for progress tracking."""
        await ctx.info("Submitting indexing job")
        metadata = {
            "vendor": vendor,
            "framework": framework,
            "language": language,
            "domain": domain,
            "subdomain": subdomain,
            "topics": topics or [],
            "source_kind": source_kind,
        }
        if manifest_path:
            job = job_manager.submit_job(
                JobType.MANIFEST_INGEST, manifest_path=manifest_path
            )
            await ctx.info(f"Created manifest ingest job: {job.job_id}")
            # Start background processing
            asyncio.create_task(
                job_manager.run_manifest_ingest(job.job_id, manifest_path, ctx)
            )
        elif urls:
            job = job_manager.submit_job(JobType.URL_INGEST, urls=urls)
            await ctx.info(
                f"Created URL ingest job: {job.job_id} with {len(urls)} URLs"
            )
            asyncio.create_task(
                job_manager.run_url_ingest(job.job_id, urls, metadata, ctx)
            )
        else:
            raise ValueError("Either manifest_path or urls must be provided")
        return {
            "job_id": job.job_id,
            "status": job.status,
            "items_total": job.items_total,
        }

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def get_job_status(
        job_id: Annotated[
            str, Field(description="Job identifier from submit_index_job")
        ],
        ctx: Context = CurrentContext(),
    ) -> dict | None:
        """Get current status and progress of an indexing job."""
        await ctx.info(f"Fetching job status: {job_id}")
        job = job_manager.get_job(job_id)
        return job.model_dump() if job else None

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def list_jobs(
        status: Annotated[
            str | None,
            Field(
                description="Filter by status (pending, running, completed, failed, cancelled)"
            ),
        ] = None,
        ctx: Context = CurrentContext(),
    ) -> list[dict]:
        """List all indexing jobs, optionally filtered by status."""
        await ctx.info("Listing jobs")
        jobs = job_manager.list_jobs(status=status)
        return [job.model_dump() for job in jobs]

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
    )
    async def cancel_job(
        job_id: Annotated[str, Field(description="Job identifier to cancel")],
        ctx: Context = CurrentContext(),
    ) -> dict:
        """Cancel a pending or running indexing job."""
        await ctx.info(f"Cancelling job: {job_id}")
        cancelled = job_manager.cancel_job(job_id)
        return {"job_id": job_id, "cancelled": cancelled}

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def agentic_research(
        query: Annotated[
            str,
            Field(description="Multi-step research query for the curated code catalog"),
        ],
        max_refinements: Annotated[
            int, Field(description="Maximum refinement iterations")
        ] = 5,
        ctx: Context = CurrentContext(),
    ) -> dict:
        """Execute multi-step agentic research using LangGraph + Ollama Cloud.

        The agent iteratively browses taxonomy, searches, inspects chunks,
        evaluates relevance, refines queries, and synthesizes a final answer
        with chunk_id citations.

        Args:
            query: Research query about code patterns, frameworks, or concepts
            max_iterations: Maximum search-refinement cycles (default 5)

        Returns:
            Answer with chunk citations, count of chunks retrieved, and timing
        """
        await ctx.info(f"Agentic research query: {query}")
        try:
            from .agent import execute_research

            result = await execute_research(
                query=query,
                service=active_service,
                max_iterations=max_refinements,
            )
            await ctx.info(
                f"Research done: {len(result.get('chunks_retrieved', []))} chunks, "
                f"{result.get('refinements', 0)} refinements, "
                f"{result.get('elapsed_seconds', 0):.1f}s"
            )
            return {"status": "success", **result}
        except Exception as e:
            await ctx.error(f"Agentic research failed: {e}")
            return {"status": "error", "query": query, "error": str(e)}

    @mcp.resource("coderag://config")
    def get_config() -> dict:
        return {
            "server_name": SETTINGS.server_name,
            "db_path": SETTINGS.db_path,
            "tables": {
                "documents": SETTINGS.documents_table,
                "chunks": SETTINGS.chunks_table,
                "concepts": SETTINGS.concepts_table,
                "relations": SETTINGS.relations_table,
            },
            "embed_dim": SETTINGS.embed_dim,
        }

    @mcp.resource("coderag://metrics")
    def get_metrics() -> dict:
        """Returns aggregated query metrics and performance data."""
        obs_store = get_observability_store()
        if not obs_store:
            return {"error": "Observability not initialized"}
        return obs_store.get_metrics_summary()

    @mcp.resource("coderag://logs")
    def get_query_logs() -> list[dict]:
        """Returns recent query execution logs."""
        obs_store = get_observability_store()
        if not obs_store:
            return []
        return obs_store.get_recent_logs(50)

    @mcp.resource("coderag://jobs")
    def get_active_jobs() -> list[dict]:
        """Returns list of active (pending or running) indexing jobs."""
        jobs = job_manager.list_jobs()
        return [job.model_dump() for job in jobs]

    # Prompts for agent guidance
    @mcp.prompt
    def prompt_search_code_examples(
        query: str,
        framework: str | None = None,
        language: str | None = None,
        domain: str | None = None,
    ) -> str:
        """Structured guide for searching code examples effectively."""
        return search_code_examples(
            query, framework=framework, language=language, domain=domain
        )

    @mcp.prompt
    def prompt_analyze_chunk(
        chunk_id: str,
        depth: str = "standard",
    ) -> str:
        """Guide for analyzing a retrieved chunk in full context."""
        return analyze_chunk_context(chunk_id, depth=depth)

    @mcp.prompt
    def prompt_compare_frameworks(
        concept: str,
        frameworks: list[str],
        language: str | None = None,
    ) -> str:
        """Compare how different frameworks implement a concept."""
        return compare_framework_implementations(concept, frameworks, language=language)

    @mcp.prompt
    def prompt_indexing_workflow(
        source_type: str = "documentation",
        batch_size: str = "small",
    ) -> str:
        """Guide for adding new content to the catalog."""
        return guide_indexing_workflow(source_type, batch_size=batch_size)

    @mcp.prompt
    def prompt_discover_catalog(
        focus_area: str | None = None,
    ) -> str:
        """Discover what domains, frameworks, and topics are available."""
        return discover_catalog_capabilities(focus_area=focus_area)

    return mcp


def run_server() -> None:
    logging.basicConfig(level=logging.INFO)
    # Initialize observability before server start
    setup_observability()
    build_mcp().run(show_banner=False)
