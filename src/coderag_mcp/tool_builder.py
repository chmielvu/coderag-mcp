from __future__ import annotations

from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from .models import SearchFilters
from .service import CodeRAGService


class SearchExamplesInput(BaseModel):
    query: str = Field(
        description="Search query for hybrid FTS+vector+rerank retrieval"
    )
    domain: str | None = Field(
        None,
        description="Domain filter (web_api, ai_ml, vector_db, data_science, devops, frontend, ...)",
    )
    subdomain: str | None = Field(None, description="Subdomain filter")
    framework: str | None = Field(
        None, description="Framework filter (fastapi, react, lancedb, langchain, ...)"
    )
    language: str | None = Field(
        None, description="Language filter (python, typescript, javascript, ...)"
    )
    topics: list[str] | None = Field(None, description="Topic tags for filtering")
    limit: int = Field(5, description="Max results to return", ge=1, le=20)


class BrowseTaxonomyInput(BaseModel):
    domain: str | None = Field(None, description="Filter to specific domain")
    subdomain: str | None = Field(None, description="Filter to specific subdomain")
    topic: str | None = Field(None, description="Filter to specific topic")


class GetChunkInput(BaseModel):
    chunk_id: str = Field(description="Chunk identifier from search_examples results")
    include_neighbors: bool = Field(
        True, description="Include sibling chunks from same document"
    )
    include_relations: bool = Field(
        True, description="Include related chunks via relation graph"
    )


class ExplainSearchInput(BaseModel):
    query: str = Field(description="Query to explain retrieval behavior for")
    domain: str | None = Field(None, description="Domain filter used in the search")
    subdomain: str | None = Field(
        None, description="Subdomain filter used in the search"
    )
    framework: str | None = Field(
        None, description="Framework filter used in the search"
    )
    language: str | None = Field(None, description="Language filter used in the search")
    topics: list[str] | None = Field(
        None, description="Topic filters used in the search"
    )
    limit: int = Field(5, description="Results limit used", ge=1, le=20)


def _build_filters(
    domain: str | None = None,
    subdomain: str | None = None,
    framework: str | None = None,
    language: str | None = None,
    topics: list[str] | None = None,
) -> SearchFilters:
    return SearchFilters(
        domain=domain,
        subdomain=subdomain,
        framework=framework,
        language=language,
        topics=topics or [],
    )


def _format_search_results(results: list[Any]) -> str:
    if not results:
        return "No results found. Consider broadening the query or checking available domains via browse_taxonomy."

    lines = [f"Found {len(results)} result(s):\n"]
    for i, r in enumerate(results, 1):
        if isinstance(r, dict):
            chunk_id = r.get("chunk_id")
            if not chunk_id:
                bp = r.get("best_passage", {})
                chunk_id = bp.get("chunk_id") if isinstance(bp, dict) else None
            if not chunk_id:
                chunk_id = r.get("document_id", "?")
            title = r.get("title", "Untitled")
            excerpt = r.get("excerpt") or r.get("best_passage", {}).get("excerpt", "")
            framework = r.get("framework", "")
            language = r.get("language", "")
            score = r.get("score", 0)
            lines.append(
                f"{i}. [{chunk_id}] {title} ({framework}/{language}) score={score:.4f}\n"
                f"   {excerpt[:300]}"
            )
    return "\n".join(lines)


def _search_examples(service: CodeRAGService, **kwargs: Any) -> str:
    filters = _build_filters(
        domain=kwargs.get("domain"),
        subdomain=kwargs.get("subdomain"),
        framework=kwargs.get("framework"),
        language=kwargs.get("language"),
        topics=kwargs.get("topics"),
    )
    limit = kwargs.get("limit", 5)
    results, _explanation = service.search_examples(
        query=kwargs["query"],
        filters=filters,
        limit=limit,
        mode="compact",
        include_related=False,
    )
    return _format_search_results([r.model_dump() for r in results])


def _browse_taxonomy(service: CodeRAGService, **kwargs: Any) -> str:
    results = service.browse_taxonomy(
        domain=kwargs.get("domain"),
        subdomain=kwargs.get("subdomain"),
        topic=kwargs.get("topic"),
    )
    if not results:
        return "No taxonomy entries found for the given filters."

    by_domain: dict[str, dict[str, list[str]]] = {}
    for entry in results:
        domain = entry.get("domain", "unknown")
        subdomain = entry.get("subdomain", "unknown")
        topics = entry.get("topics", [])
        domain_map = by_domain.setdefault(domain, {})
        domain_map[subdomain] = topics

    lines = [f"Taxonomy overview ({len(results)} entries):\n"]
    for domain in sorted(by_domain):
        lines.append(f"\nDomain: {domain}")
        for subdomain in sorted(by_domain[domain]):
            topics = by_domain[domain][subdomain]
            lines.append(f"  Subdomain: {subdomain}")
            if topics:
                lines.append(f"    Topics: {', '.join(sorted(topics)[:10])}")
    return "\n".join(lines)


def _get_chunk(service: CodeRAGService, **kwargs: Any) -> str:
    result = service.get_chunk(
        chunk_id=kwargs["chunk_id"],
        include_document=True,
        include_neighbors=kwargs.get("include_neighbors", True),
        include_relations=kwargs.get("include_relations", True),
    )
    if result is None:
        return f"Chunk '{kwargs['chunk_id']}' not found in the knowledge base."

    lines = [
        f"[{result['chunk_id']}] {result['title']}",
        f"Framework: {result['framework']}  Language: {result['language']}",
        f"Domain: {result['domain']}/{result['subdomain']}",
        f"Chunk kind: {result['chunk_kind']}  Section: {result['section_path']}",
    ]
    if result.get("topics"):
        lines.append(f"Topics: {', '.join(result['topics'])}")
    if result.get("symbols"):
        lines.append(f"Symbols: {', '.join(result['symbols'])}")
    if result.get("imports"):
        lines.append(f"Imports: {', '.join(result['imports'])}")
    if result.get("sibling_chunk_ids"):
        lines.append(f"Sibling chunks: {', '.join(result['sibling_chunk_ids'][:5])}")
    if result.get("related_chunk_ids"):
        lines.append(f"Related chunks: {', '.join(result['related_chunk_ids'][:5])}")
    lines.append(f"\nSummary: {result['summary']}")
    lines.append(f"\nContent:\n{result['content'][:3000]}")
    return "\n".join(lines)


def _explain_search(service: CodeRAGService, **kwargs: Any) -> str:
    filters = _build_filters(
        domain=kwargs.get("domain"),
        subdomain=kwargs.get("subdomain"),
        framework=kwargs.get("framework"),
        language=kwargs.get("language"),
        topics=kwargs.get("topics"),
    )
    explanation = service.explain_search(
        query=kwargs["query"],
        filters=filters,
        limit=kwargs.get("limit", 5),
    )
    lines = [
        f"Search Explanation for: '{explanation.get('query', '?')}'",
        f"Classified intent: {explanation.get('intent', '?')}",
    ]
    if explanation.get("concept_hits"):
        lines.append(f"Matched concepts: {', '.join(explanation['concept_hits'])}")
    if explanation.get("hybrid_candidates"):
        lines.append(
            f"Hybrid branch candidates: {explanation['hybrid_candidates'][:5]}"
        )
    if explanation.get("code_candidates"):
        lines.append(f"Code branch candidates: {explanation['code_candidates'][:5]}")
    if explanation.get("expanded_candidates"):
        lines.append(
            f"Relation-expanded candidates: {explanation['expanded_candidates'][:5]}"
        )
    if explanation.get("reranked_candidates"):
        lines.append(f"Final reranked order: {explanation['reranked_candidates'][:5]}")
    if explanation.get("bonus_breakdown"):
        lines.append(f"Bonus scoring: {explanation['bonus_breakdown']}")
    return "\n".join(lines)


def build_research_tools(service: CodeRAGService) -> list[StructuredTool]:
    return [
        StructuredTool.from_function(
            func=lambda **kw: _search_examples(service, **kw),
            name="search_examples",
            description=(
                "Search curated code cookbooks using hybrid FTS+vector+rerank retrieval. "
                "Returns top code chunks with excerpts and metadata. "
                "Use framework/language/domain filters to narrow results."
            ),
            args_schema=SearchExamplesInput,
        ),
        StructuredTool.from_function(
            func=lambda **kw: _browse_taxonomy(service, **kw),
            name="browse_taxonomy",
            description=(
                "Explore available domains, subdomains, frameworks, and topics in the catalog. "
                "Use this BEFORE searching if the query domain is unclear."
            ),
            args_schema=BrowseTaxonomyInput,
        ),
        StructuredTool.from_function(
            func=lambda **kw: _get_chunk(service, **kw),
            name="get_chunk",
            description=(
                "Fetch full content of a specific chunk including summary, code, metadata, "
                "sibling chunks, and related chunks via the relation graph. "
                "Use this to inspect promising search results in detail."
            ),
            args_schema=GetChunkInput,
        ),
        StructuredTool.from_function(
            func=lambda **kw: _explain_search(service, **kw),
            name="explain_search",
            description=(
                "Understand the retrieval mechanics for a query: intent classification, "
                "which search branches contributed candidates, concept matching, "
                "and reranking decisions. Use this to debug why results are insufficient."
            ),
            args_schema=ExplainSearchInput,
        ),
    ]
