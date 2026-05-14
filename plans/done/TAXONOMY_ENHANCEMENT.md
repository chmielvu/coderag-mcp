# Taxonomy Enhancement Analysis

**Purpose:** Expand codeRAG taxonomy for comprehensive library documentation + code snippets coverage

**Date:** 2026-05-13

---

## Research Summary

### Systems Analyzed

| System | Taxonomy Style | Key Insight |
|--------|---------------|-------------|
| **GitHub Topics** | Flat tags, emergent clusters | Most comprehensive, 150+ topics in active use |
| **PyPI Classifiers** | Hierarchical (::) separators | Topic :: Software Development :: Testing pattern |
| **DevDocs** | Framework-centric | One entry per framework, no domain grouping |
| **Real Python** | 3-tier (skill + domain + tech) | Skill levels (basics/intermediate/advanced) useful |
| **Awesome Lists** | 27 categories, 3-level depth | Domain-first organization |
| **Hugging Face** | Task-based + modality | Functional categorization (text-generation, image-classification) |
| **Continue.dev** | Language + framework metadata | Simple but covers all major languages |

### Universal Patterns

1. **Domain-first organization** - All systems use domains as primary buckets
2. **Framework within domain** - React under frontend, Django under backend
3. **Cross-cutting tags** - Security, performance, testing as tags not domains
4. **Language as dimension** - Separate from domain (can filter by language + domain)
5. **2-3 level depth** - Shallow hierarchy optimal for discoverability

---

## Current Taxonomy vs Recommended Coverage

### Current State (13 entries)

```
retrieval (5)    → rag, vector-databases, reranking, embeddings, search
agent-systems (3) → mcp, coding-agents, tool-calling  
models (2)       → llms, prompting
data (3)         → ingestion, chunking, evaluation
```

### Missing Coverage

| Domain | Critical Missing Subdomains |
|--------|----------------------------|
| **Web Development** | frontend, backend, full-stack |
| **Data Science** | data-manipulation, visualization, ml-frameworks |
| **Testing** | unit-testing, integration-testing, e2e-testing |
| **DevOps** | containerization, ci-cd, infrastructure |
| **Languages** | typescript, javascript, python, rust, go |
| **Security** | authentication, encryption, vulnerability |
| **Mobile** | cross-platform, ios, android |

### Statistics

| Metric | Current | Recommended Coverage | Gap |
|--------|---------|---------------------|-----|
| Domains | 4 | 9-10 | +125-150% |
| Subdomains | 13 | 35-40 | +170-200% |
| Topics | ~40 | ~150-200 | +275-400% |

---

## Proposed Expanded Taxonomy

### Design Principles

1. **Retain original domains** (retrieval, agent-systems, models, data) - they're AI/retrieval focused and valid
2. **Add major library domains** - web, data-science, testing, devops, languages
3. **Cross-cutting topics** - security, performance, accessibility as tags within existing domains
4. **Framework-specific topics** - react, fastapi, pytest within their respective subdomains

### Domain-by-Domain Expansion

#### NEW: web-development

```python
TaxonomyEntry("web-development", "frontend", (
    "react", "vue", "angular", "svelte",
    "components", "state-management", "routing", 
    "styling", "hooks", "props", "context"
)),
TaxonomyEntry("web-development", "backend", (
    "fastapi", "django", "express", "flask", "nestjs",
    "routing", "middleware", "authentication",
    "database-integration", "serialization", "validation"
)),
TaxonomyEntry("web-development", "full-stack", (
    "nextjs", "remix", "nuxt", "ssr", "ssg",
    "api-routes", "data-fetching", "hydration"
)),
```

#### NEW: data-science

```python
TaxonomyEntry("data-science", "data-manipulation", (
    "pandas", "numpy", "dataframes", "series",
    "array-operations", "grouping", "merging", "filtering"
)),
TaxonomyEntry("data-science", "visualization", (
    "matplotlib", "seaborn", "plotly", "streamlit", "gradio",
    "charts", "plots", "dashboards", "interactive-viz"
)),
TaxonomyEntry("data-science", "ml-frameworks", (
    "scikit-learn", "tensorflow", "pytorch", "keras",
    "model-training", "inference", "preprocessing", "features"
)),
```

#### NEW: testing

```python
TaxonomyEntry("testing", "unit-testing", (
    "pytest", "unittest", "jest", "mocha", "vitest",
    "fixtures", "mocking", "assertions", "test-discovery"
)),
TaxonomyEntry("testing", "integration-testing", (
    "testcontainers", "factory_boy", "supertest",
    "database-testing", "api-testing", "service-mocks"
)),
TaxonomyEntry("testing", "e2e-testing", (
    "playwright", "cypress", "selenium", "puppeteer",
    "browser-automation", "page-objects", "selectors"
)),
```

#### NEW: devops

```python
TaxonomyEntry("devops", "containerization", (
    "docker", "docker-compose", "kubernetes", "helm",
    "containers", "orchestration", "images", "volumes"
)),
TaxonomyEntry("devops", "ci-cd", (
    "github-actions", "gitlab-ci", "jenkins", "circleci",
    "pipelines", "workflows", "deployment", "automation"
)),
TaxonomyEntry("devops", "infrastructure", (
    "terraform", "ansible", "cloudformation",
    "infrastructure-as-code", "provisioning", "configuration"
)),
```

#### NEW: languages

```python
TaxonomyEntry("languages", "typescript", (
    "type-system", "generics", "decorators", "utility-types",
    "interfaces", "type-inference", "type-guards", "modules"
)),
TaxonomyEntry("languages", "python", (
    "type-hints", "async-await", "decorators", "dataclasses",
    "context-managers", "generators", "stdlib", "packages"
)),
TaxonomyEntry("languages", "javascript", (
    "es6-features", "async-await", "promises", "modules",
    "builtins", "dom-manipulation", "event-handling"
)),
TaxonomyEntry("languages", "rust", (
    "ownership", "lifetimes", "traits", "error-handling",
    "cargo", "crates", "unsafe", "concurrency"
)),
TaxonomyEntry("languages", "go", (
    "goroutines", "channels", "interfaces", "error-handling",
    "modules", "packages", "concurrency-patterns"
)),
```

#### RETAINED: retrieval (existing)

```python
# Keep existing - already covers vector search domain well
TaxonomyEntry("retrieval", "rag", ("graphrag", "hybrid-search", "citation-grounding", "corrective-rag")),
TaxonomyEntry("retrieval", "vector-databases", ("lancedb", "qdrant", "milvus", "chromadb", "pinecone")),
TaxonomyEntry("retrieval", "reranking", ("cross-encoders", "colbert", "result-fusion")),
TaxonomyEntry("retrieval", "embeddings", ("code-embeddings", "semantic-search", "multivector")),
TaxonomyEntry("retrieval", "search", ("bm25", "fts", "query-rewriting", "faceting")),
```

#### RETAINED: agent-systems (existing)

```python
TaxonomyEntry("agent-systems", "mcp", ("tool-design", "tool-routing", "resource-design", "prompts")),
TaxonomyEntry("agent-systems", "coding-agents", ("retrieval-policy", "grounded-generation", "code-search")),
TaxonomyEntry("agent-systems", "tool-calling", ("function-calling", "structured-output", "permissions")),
```

#### RETAINED: models (existing)

```python
TaxonomyEntry("models", "llms", ("reasoning-models", "inference", "provider-apis", "context-window")),
TaxonomyEntry("models", "prompting", ("prompt-templates", "system-prompts", "guardrails", "chain-of-thought")),
```

#### RETAINED: data (existing)

```python
TaxonomyEntry("data", "ingestion", ("manifest-design", "source-curation", "provenance", "batch-processing")),
TaxonomyEntry("data", "chunking", ("code-chunking", "markdown-chunking", "notebook-chunking", "ast-chunking")),
TaxonomyEntry("data", "evaluation", ("ragas", "retrieval-eval", "gold-datasets", "metrics")),
```

---

## Implementation Approach

### Option 1: Hardcoded Expansion (Current Approach)

**Pros:**
- Maintains strict validation
- Ensures consistency
- Simple implementation

**Cons:**
- Requires code changes for each new entry
- Still limited to predefined categories
- Maintenance overhead

**Implementation:**
```python
# taxonomy.py - expand _TAXONOMY tuple
_TAXONOMY = (
    # Keep original 13 entries
    TaxonomyEntry("retrieval", "rag", ...),
    # ... existing entries ...
    
    # Add new domains
    TaxonomyEntry("web-development", "frontend", ...),
    TaxonomyEntry("web-development", "backend", ...),
    # ... 20+ new entries
)
```

### Option 2: Dual Taxonomy (Recommended)

**Structure:**
```python
class TaxonomyEntry:
    domain: str
    subdomain: str
    curated_topics: tuple[str, ...]  # Predefined, validated
    suggested_topics: tuple[str, ...]  # Recommended but optional
```

**Validation Logic:**
```python
def validate_taxonomy(domain: str, subdomain: str, topics: list[str], mode: str = "curated"):
    if mode == "curated":
        # Strict validation - must match predefined
        ...
    elif mode == "flexible":
        # Only validate domain/subdomain format
        # Allow any topics (user-defined)
        ...
```

**Pros:**
- Strict for curated content
- Flexible for user snippets
- No breaking changes

### Option 3: Suggested Topics (Hybrid)

**Structure:**
```python
# Suggested topics per domain/subdomain (not enforced)
SUGGESTED_TOPICS = {
    ("web-development", "frontend"): ["react", "vue", "angular", ...],
    ("testing", "unit-testing"): ["pytest", "jest", "unittest", ...],
}

def validate_taxonomy(domain: str, subdomain: str, topics: list[str]):
    # Validate domain/subdomain exists
    entry = get_taxonomy_entry(domain, subdomain)
    if entry is None:
        raise ValueError(f"Unknown domain/subdomain: {domain}/{subdomain}")
    
    # Topics are SUGGESTED, not enforced
    unknown_topics = [t for t in topics if t not in entry.topics]
    if unknown_topics:
        logger.warning(f"Non-standard topics: {unknown_topics}")
    
    return domain, subdomain, topics  # Accept all topics
```

**Pros:**
- Guides users toward consistency
- Allows personal categorization
- Logs warnings for review

---

## Prioritized Recommendations

### Priority 1: Expand Domain Coverage (Immediate)

Add missing domains to cover major library categories:
- web-development (frontend, backend, full-stack)
- data-science (data-manipulation, visualization, ml-frameworks)
- testing (unit-testing, integration-testing, e2e-testing)
- devops (containerization, ci-cd, infrastructure)

**Effort:** Low - add entries to _TAXONOMY tuple

### Priority 2: Relax Topic Validation (Medium Term)

Change from strict topic validation to suggested topics:
- Validate domain/subdomain (must exist)
- Accept any topics (warn for non-standard)

**Effort:** Medium - modify validate_taxonomy function

### Priority 3: Add Language-Specific Subdomains

Add language-focused entries:
- languages/typescript, languages/python, languages/javascript, etc.

**Effort:** Low - add entries

### Priority 4: Add Cross-Cutting Tags

Add optional tag dimension separate from taxonomy:
```python
# In models.py
class SourceRecord:
    # ... existing fields ...
    tags: list[str]  # Free-form tags (security, performance, etc.)
```

**Effort:** Medium - schema change + UI/API updates

---

## Complete Proposed Taxonomy (40 entries)

```python
_TAXONOMY = (
    # === RETRIEVAL (retained) ===
    TaxonomyEntry("retrieval", "rag", ("graphrag", "hybrid-search", "citation-grounding", "corrective-rag")),
    TaxonomyEntry("retrieval", "vector-databases", ("lancedb", "qdrant", "milvus", "chromadb", "pinecone", "weaviate")),
    TaxonomyEntry("retrieval", "reranking", ("cross-encoders", "colbert", "result-fusion", "rrf")),
    TaxonomyEntry("retrieval", "embeddings", ("code-embeddings", "semantic-search", "multivector", "voyage", "openai-embeddings")),
    TaxonomyEntry("retrieval", "search", ("bm25", "fts", "query-rewriting", "faceting", "hybrid")),
    
    # === AGENT-SYSTEMS (retained) ===
    TaxonomyEntry("agent-systems", "mcp", ("tool-design", "tool-routing", "resource-design", "prompts", "fastmcp")),
    TaxonomyEntry("agent-systems", "coding-agents", ("retrieval-policy", "grounded-generation", "code-search", "autonomous")),
    TaxonomyEntry("agent-systems", "tool-calling", ("function-calling", "structured-output", "permissions", "schemas")),
    
    # === MODELS (retained) ===
    TaxonomyEntry("models", "llms", ("reasoning-models", "inference", "provider-apis", "context-window", "tokenization")),
    TaxonomyEntry("models", "prompting", ("prompt-templates", "system-prompts", "guardrails", "chain-of-thought", "few-shot")),
    
    # === DATA (retained) ===
    TaxonomyEntry("data", "ingestion", ("manifest-design", "source-curation", "provenance", "batch-processing", "streaming")),
    TaxonomyEntry("data", "chunking", ("code-chunking", "markdown-chunking", "notebook-chunking", "ast-chunking", "semantic-chunking")),
    TaxonomyEntry("data", "evaluation", ("ragas", "retrieval-eval", "gold-datasets", "metrics", "faithfulness")),
    
    # === WEB-DEVELOPMENT (new) ===
    TaxonomyEntry("web-development", "frontend", ("react", "vue", "angular", "svelte", "components", "state-management", "routing", "styling", "hooks")),
    TaxonomyEntry("web-development", "backend", ("fastapi", "django", "express", "flask", "nestjs", "routing", "middleware", "authentication", "serialization")),
    TaxonomyEntry("web-development", "full-stack", ("nextjs", "remix", "nuxt", "ssr", "ssg", "api-routes", "data-fetching")),
    
    # === DATA-SCIENCE (new) ===
    TaxonomyEntry("data-science", "data-manipulation", ("pandas", "numpy", "dataframes", "series", "array-operations", "grouping", "filtering")),
    TaxonomyEntry("data-science", "visualization", ("matplotlib", "seaborn", "plotly", "streamlit", "gradio", "charts", "dashboards")),
    TaxonomyEntry("data-science", "ml-frameworks", ("scikit-learn", "tensorflow", "pytorch", "keras", "model-training", "inference")),
    
    # === TESTING (new) ===
    TaxonomyEntry("testing", "unit-testing", ("pytest", "unittest", "jest", "mocha", "vitest", "fixtures", "mocking", "assertions")),
    TaxonomyEntry("testing", "integration-testing", ("testcontainers", "factory_boy", "supertest", "database-testing", "api-testing")),
    TaxonomyEntry("testing", "e2e-testing", ("playwright", "cypress", "selenium", "puppeteer", "browser-automation", "page-objects")),
    
    # === DEVOPS (new) ===
    TaxonomyEntry("devops", "containerization", ("docker", "docker-compose", "kubernetes", "helm", "containers", "orchestration")),
    TaxonomyEntry("devops", "ci-cd", ("github-actions", "gitlab-ci", "jenkins", "pipelines", "workflows", "deployment")),
    TaxonomyEntry("devops", "infrastructure", ("terraform", "ansible", "cloudformation", "infrastructure-as-code", "provisioning")),
    
    # === LANGUAGES (new) ===
    TaxonomyEntry("languages", "typescript", ("type-system", "generics", "decorators", "utility-types", "interfaces", "type-inference")),
    TaxonomyEntry("languages", "python", ("type-hints", "async-await", "decorators", "dataclasses", "context-managers", "stdlib")),
    TaxonomyEntry("languages", "javascript", ("es6-features", "async-await", "promises", "modules", "builtins", "dom-manipulation")),
    TaxonomyEntry("languages", "rust", ("ownership", "lifetimes", "traits", "error-handling", "cargo", "concurrency")),
    TaxonomyEntry("languages", "go", ("goroutines", "channels", "interfaces", "error-handling", "modules", "concurrency-patterns")),
    
    # === SECURITY (new) ===
    TaxonomyEntry("security", "authentication", ("oauth", "jwt", "session", "passport", "auth-libraries")),
    TaxonomyEntry("security", "encryption", ("tls", "ssl", "crypto-libraries", "key-management")),
    TaxonomyEntry("security", "vulnerability", ("scanning", "owasp", "security-headers", "csrf", "xss")),
    
    # === MOBILE (new) ===
    TaxonomyEntry("mobile", "cross-platform", ("flutter", "react-native", "expo", "capacitor", "ionic")),
    TaxonomyEntry("mobile", "ios", ("swift", "swiftui", "uikit", "objective-c")),
    TaxonomyEntry("mobile", "android", ("kotlin", "jetpack-compose", "java-android", "xml-layouts")),
    
    # === API-DESIGN (new) ===
    TaxonomyEntry("api-design", "rest", ("openapi", "swagger", "rest-endpoints", "http-methods")),
    TaxonomyEntry("api-design", "graphql", ("graphql-schema", "resolvers", "apollo", "subscriptions")),
    TaxonomyEntry("api-design", "rpc", ("grpc", "protobuf", "rpc-frameworks")),
)
```

---

## Statistics Comparison

| Metric | Current | Proposed | Coverage |
|--------|---------|----------|----------|
| **Domains** | 4 | 10 | +150% |
| **Subdomains** | 13 | 40 | +207% |
| **Topics** | ~40 | ~200 | +400% |

### Coverage by Domain

| Domain | Subdomains | Topics | Coverage |
|--------|-----------|--------|----------|
| retrieval | 5 | ~25 | ✅ Excellent |
| agent-systems | 3 | ~15 | ✅ Good |
| models | 2 | ~10 | ✅ Adequate |
| data | 3 | ~15 | ✅ Good |
| web-development | 3 | ~30 | ✅ NEW - covers major frameworks |
| data-science | 3 | ~25 | ✅ NEW - covers pandas/numpy/ml |
| testing | 3 | ~20 | ✅ NEW - covers pytest/jest/playwright |
| devops | 3 | ~20 | ✅ NEW - covers docker/k8s/ci-cd |
| languages | 5 | ~30 | ✅ NEW - covers ts/py/js/rust/go |
| security | 3 | ~15 | ✅ NEW - covers auth/encryption |
| mobile | 3 | ~15 | ✅ NEW - covers flutter/react-native |
| api-design | 3 | ~15 | ✅ NEW - covers rest/graphql |

---

## Migration Path

### Phase 1: Add New Domains (Non-Breaking)

1. Add new TaxonomyEntry tuples to `_TAXONOMY`
2. Update `seed_concepts()` to generate new concept rows
3. Run `coderag-mcp reset-db` to seed new concepts
4. Existing documents/chunks unchanged

### Phase 2: Relax Topic Validation (Breaking Change)

1. Modify `validate_taxonomy()` to warn instead of raise
2. Add `mode` parameter ("strict" | "flexible")
3. Update CLI and API to pass mode parameter
4. Re-validate existing data (may need manual cleanup)

### Phase 3: Add Cross-Cutting Tags (Schema Change)

1. Add `tags` field to SourceRecord, DocumentRecord, ChunkRecord
2. Add LABEL_LIST index for tags
3. Update search filters to support tags
4. Re-ingest sources with new metadata

---

## Conclusion

**Current taxonomy is AI/retrieval-focused and misses major library documentation categories.**

**Recommended Actions:**
1. **Immediate:** Add 27 new TaxonomyEntry entries covering web, data-science, testing, devops, languages, security, mobile, api-design
2. **Medium-term:** Relax topic validation to allow user-defined topics within validated domains
3. **Long-term:** Add cross-cutting tags dimension for security, performance, accessibility

**Expected Outcome:**
- 10 domains covering all major library/framework categories
- 40 subdomains for granular categorization
- ~200 suggested topics for consistent indexing
- Flexibility for personal code snippets outside curated topics