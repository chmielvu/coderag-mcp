"""FastMCP prompts for guiding agents to use the codeRAG MCP effectively.

Prompts are reusable template strings that help agents understand how to
interact with the MCP tools and resources. They provide context, structure,
and best practices for common workflows.
"""

from __future__ import annotations


def search_code_examples(
    query: str,
    framework: str | None = None,
    language: str | None = None,
    domain: str | None = None,
    include_context: bool = True,
) -> str:
    """Generate a structured prompt for searching code examples in the catalog.

    This prompt guides agents on how to formulate search queries and use
    filters effectively to find relevant code examples.

    Args:
        query: The search query describing what code pattern/concept to find
        framework: Optional framework filter (e.g., 'react', 'fastapi', 'pytorch')
        language: Optional language filter (e.g., 'python', 'typescript', 'javascript')
        domain: Optional domain filter (e.g., 'web-frontend', 'data-science', 'ml-ai')
        include_context: Whether to include usage context and tips

    Returns:
        A formatted prompt string for the agent to use
    """
    prompt = f'Search the codeRAG catalog for examples related to: "{query}"\n\n'
    prompt += f'Use the `search_examples` tool with these parameters:\n- query: "{query}"\n'

    filters = []
    if framework:
        filters.append(f'- framework: "{framework}"')
    if language:
        filters.append(f'- language: "{language}"')
    if domain:
        filters.append(f'- domain: "{domain}"')

    if filters:
        prompt += "\nApply these filters for precision:\n" + "\n".join(filters) + "\n"

    if include_context:
        prompt += """
## Search Strategy Tips

1. **Start broad, then narrow**: If results are too general, add filters
2. **Use domain-specific terms**: "state management" for frontend, "tensor operations" for ML
3. **Check related chunks**: After finding a hit, use `get_chunk` with `include_relations=True`
4. **Browse taxonomy first**: Use `browse_taxonomy` to discover available domains/topics

## After Getting Results

- Use `get_chunk(chunk_id, include_document=True)` for full document context
- Use `get_chunk(chunk_id, include_relations=True)` to find related code patterns
- Use `explain_search(query)` to understand why results matched

## Common Query Patterns

| Intent | Query Example |
|--------|---------------|
| API usage | "how to use useEffect cleanup" |
| Pattern search | "singleton pattern implementation" |
| Error handling | "error handling in async functions" |
| Integration | "fastapi with postgresql connection" |
"""

    return prompt


def analyze_chunk_context(
    chunk_id: str,
    depth: str = "standard",
    include_siblings: bool = True,
    include_relations: bool = True,
) -> str:
    """Generate a prompt for analyzing a retrieved chunk in full context.

    This prompt guides agents on how to extract maximum value from a
    retrieved code chunk by examining its surrounding context.

    Args:
        chunk_id: The chunk identifier from search results
        depth: Analysis depth ('quick', 'standard', 'deep')
        include_siblings: Whether to fetch sibling chunks for context
        include_relations: Whether to fetch related chunks

    Returns:
        A formatted prompt string for chunk analysis
    """
    prompt = f"Analyze chunk {chunk_id} from the codeRAG catalog.\n\n"

    if depth == "quick":
        prompt += f'Use `get_chunk(chunk_id="{chunk_id}")` for a quick view with:\n'
        prompt += "- Summary and content\n- Basic metadata (framework, language, domain)\n"
    elif depth == "deep":
        prompt += f"""Use `get_chunk(
    chunk_id="{chunk_id}",
    include_document=True,
    include_neighbors=True,
    include_relations=True
)` for comprehensive analysis with:
- Full parent document metadata and source URL
- Sibling chunks (same document, different sections)
- Related chunks from concept similarity

Then analyze:
1. **Document context**: What document does this belong to? What's the source?
2. **Section context**: Where does this chunk fit in the document structure?
3. **Related patterns**: What other code is semantically similar?
4. **Symbols/imports**: What functions/classes/modules are involved?
"""
    else:  # standard
        prompt += f'Use `get_chunk(chunk_id="{chunk_id}", include_document=True)` for:\n'
        prompt += "- Summary and content\n- Parent document metadata\n- Framework, language, domain classification\n\n"

    if include_siblings and depth != "deep":
        prompt += """
## Sibling Analysis

If you need more context from the same document, use `get_chunk` results to:
- Check `sibling_chunk_ids` for adjacent code/docs
- Read chunks that precede/follow for implementation flow
"""

    if include_relations and depth != "deep":
        prompt += f"""
## Related Code Patterns

Use `get_chunk(chunk_id="{chunk_id}", include_relations=True)` to discover:
- Similar implementations in other frameworks
- Related concepts and patterns
- Cross-references in the catalog
"""

    prompt += """
## Output Format

Provide:
1. **What it is**: Brief description of the chunk's purpose
2. **Where it's from**: Document title and source URL
3. **Key elements**: Main symbols, functions, or concepts
4. **How to use it**: Practical application guidance
"""

    return prompt


def compare_framework_implementations(
    concept: str,
    frameworks: list[str],
    language: str | None = None,
) -> str:
    """Generate a prompt for comparing how different frameworks implement a concept.

    This prompt helps agents find and compare similar implementations across
    multiple frameworks to understand patterns, differences, and best practices.

    Args:
        concept: The concept/pattern to compare (e.g., "state management", "routing")
        frameworks: List of frameworks to compare (e.g., ["react", "vue", "svelte"])
        language: Optional language filter for all searches

    Returns:
        A formatted prompt for framework comparison
    """
    framework_list = ", ".join(frameworks)
    prompt = f'Compare implementations of "{concept}" across these frameworks: {framework_list}\n\n'
    prompt += "## Search Strategy\n\n"
    prompt += f'For each framework, run `search_examples` with:\n- query: "{concept}"\n'
    prompt += "- framework: [specific framework]\n"
    prompt += f'- language: "{language or "any"}"\n\n'
    prompt += "Example searches:\n"

    for fw in frameworks:
        prompt += f'1. `search_examples(query="{concept}", framework="{fw}")` Find {fw} implementations\n'

    prompt += """
## Analysis Process

After retrieving results:

1. **Gather chunks**: Use `get_chunk` on the top result from each framework
2. **Extract patterns**: Identify the core implementation approach
3. **Compare differences**: Note syntax, mental model, and tradeoffs
4. **Summarize**: Create a comparison table

## Comparison Dimensions

| Aspect | What to Compare |
|--------|-----------------|
| Syntax | How is the concept expressed in code? |
| Mental model | What's the abstraction/mechanism? |
| Dependencies | What imports/packages are required? |
| Error handling | How are errors managed? |
| Performance | Any notable performance characteristics? |
| Best practices | Framework-specific recommendations? |

## Output Format

Provide a structured comparison:

"""
    prompt += f"## {concept} Comparison\n\n"
    prompt += f"### {frameworks[0]}\n- Approach: [description]\n- Key syntax: [code snippet]\n- Tradeoffs: [pros/cons]\n\n"
    if len(frameworks) > 1:
        prompt += f"### {frameworks[1]}\n... [repeat for each framework]\n\n"
    prompt += "## Recommendation\n[When to use each framework for this concept]\n"

    return prompt


def guide_indexing_workflow(
    source_type: str = "documentation",
    batch_size: str = "small",
    include_validation: bool = True,
) -> str:
    """Generate a prompt guiding the indexing workflow for new content.

    This prompt helps agents understand how to add new code examples and
    documentation to the catalog using the job-based indexing system.

    Args:
        source_type: Type of content ('documentation', 'github', 'manifest')
        batch_size: Expected batch size ('small' <10, 'medium' 10-50, 'large' >50)
        include_validation: Whether to include validation steps

    Returns:
        A formatted prompt for indexing guidance
    """
    prompt = f"Guide for indexing {source_type} into the codeRAG catalog.\n\n"
    prompt += "## Indexing Options\n\n"
    prompt += "1. **Single/few URLs**: Use `submit_index_job(urls=[...], vendor, framework, language, domain, ...)`\n"
    prompt += '2. **Manifest file**: Use `submit_index_job(manifest_path="path/to/manifest.yaml")`\n'
    prompt += "3. **CLI bulk ingest**: Run `coderag-mcp ingest-sources manifest.yaml` (local operation)\n\n"

    if source_type == "documentation":
        prompt += """## Documentation Indexing

Use `submit_index_job` with:
- urls: List of documentation URLs
- source_kind: "docs"
- vendor: Source owner (e.g., "official", "mozilla", "google")
- framework: Framework name (e.g., "react", "python")
- language: Primary language (e.g., "typescript", "python")
- domain: Domain category (use `browse_taxonomy` to discover)
- topics: Relevant topic tags

Example:
```
submit_index_job(
    urls=["https://docs.python.org/3/library/asyncio.html"],
    vendor="python",
    framework="python",
    language="python",
    domain="async-concurrency",
    source_kind="docs",
    topics=["asyncio", "concurrency", "coroutines"]
)
```
"""

    elif source_type == "github":
        prompt += """## GitHub Repository Indexing

For GitHub sources, use raw content URLs or manifest:

```
submit_index_job(
    urls=["https://raw.githubusercontent.com/org/repo/main/docs/guide.md"],
    vendor="org",
    framework="repo-framework",
    language="python",
    domain="appropriate-domain",
    source_kind="repo"
)
```

Or create a manifest.yaml with multiple sources.
"""

    elif source_type == "manifest":
        prompt += """## Manifest-Based Indexing

Create a manifest.yaml:

```yaml
sources:
  - url: https://docs.example.com/api.html
    vendor: example
    framework: example-sdk
    language: python
    domain: api-integration
    subdomain: rest-api
    topics: [api, http, sdk]
    source_kind: docs
    title: "Example API Guide"
  - url: https://raw.githubusercontent.com/org/repo/main/examples/basic.py
    vendor: org
    framework: repo-lib
    language: python
    domain: data-processing
    source_kind: repo
```

Then: `submit_index_job(manifest_path="manifest.yaml")`
"""

    if batch_size in ("medium", "large"):
        prompt += """
## Batch Job Monitoring

For larger batches, monitor progress:

1. Job starts status: "running", progress: 0.0
2. Use `get_job_status(job_id)` to check progress
3. Progress updates: items_processed / items_total
4. Completion: status: "completed" or "failed"

## Error Handling

Jobs use source-level error isolation:
- Failed sources don't stop the batch
- Check `error_message` field for partial failures
- Retry logic handles rate limits (429) automatically
"""

    if include_validation:
        prompt += """
## Validation Checklist

After indexing:
1. Use `search_examples` to verify indexed content is searchable
2. Use `browse_taxonomy` to confirm correct domain classification
3. Check `coderag://stats` resource for catalog counts
"""

    prompt += """
## Taxonomy Reference

Before indexing, browse available categories:
- `browse_taxonomy()` All domains/subdomains/topics
- `browse_taxonomy(domain="web-frontend")` Topics in specific domain

Use exact taxonomy values for proper classification.
"""

    return prompt


def discover_catalog_capabilities(
    focus_area: str | None = None,
) -> str:
    """Generate a prompt for discovering what's available in the catalog.

    This prompt helps agents explore the catalog's contents and understand
    what domains, frameworks, and topics have indexed examples.

    Args:
        focus_area: Optional area to focus discovery (e.g., 'frontend', 'ml')

    Returns:
        A formatted prompt for catalog discovery
    """
    prompt = """Discover what's available in the codeRAG catalog.

## Discovery Tools

1. **Taxonomy browse**: `browse_taxonomy()` All domains/subdomains/topics
2. **Stats overview**: Read `coderag://stats` resource Document/chunk counts
3. **Search sampling**: `search_examples(query="*", limit=10)` Sample content

"""

    if focus_area:
        prompt += f"## Focus Area: {focus_area}\n\n"
        prompt += "Start with targeted discovery:\n"
        prompt += f'- `browse_taxonomy(domain="{focus_area}")` Domains matching focus\n'
        prompt += f'- `search_examples(query="", domain="{focus_area}")` Filtered search\n'

    prompt += """
## Exploration Strategy

### Step 1: Check Stats
Read `coderag://stats` to see:
- Total documents and chunks indexed
- Available concepts and relations

### Step 2: Browse Taxonomy
Use `browse_taxonomy` to discover:
- What domains exist (e.g., web-frontend, data-science, ml-ai)
- What subdomains per domain
- What topics are tagged

### Step 3: Sample by Domain
For each interesting domain:
```
search_examples(query="", domain="web-frontend", limit=5)
```

### Step 4: Deep Dive
For interesting results:
```
get_chunk(chunk_id, include_document=True, include_relations=True)
```

## Available Domains (Common)

| Domain | Typical Content |
|--------|-----------------|
| web-frontend | React, Vue, CSS, UI patterns |
| web-backend | FastAPI, Express, APIs |
| data-science | Pandas, NumPy, visualization |
| ml-ai | PyTorch, TensorFlow, models |
| async-concurrency | asyncio, threading, parallel |
| testing-qa | pytest, unittest, mocking |

Use `browse_taxonomy()` for complete list.
"""

    return prompt