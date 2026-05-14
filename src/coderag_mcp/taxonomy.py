from __future__ import annotations

import logging
from dataclasses import dataclass

from .models import ConceptKind
from .utils import slugify

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TaxonomyEntry:
    domain: str
    subdomain: str
    topics: tuple[str, ...]


_TAXONOMY: tuple[TaxonomyEntry, ...] = (
    # === RETRIEVAL (retained) ===
    TaxonomyEntry("retrieval", "rag", ("graphrag", "hybrid-search", "citation-grounding", "corrective-rag")),
    TaxonomyEntry("retrieval", "vector-databases", ("lancedb", "qdrant", "milvus", "schema-design")),
    TaxonomyEntry("retrieval", "reranking", ("cross-encoders", "colbert", "result-fusion")),
    TaxonomyEntry("retrieval", "embeddings", ("code-embeddings", "semantic-search", "multivector")),
    TaxonomyEntry("retrieval", "search", ("bm25", "fts", "query-rewriting", "faceting")),
    # === AGENT-SYSTEMS (retained) ===
    TaxonomyEntry("agent-systems", "mcp", ("tool-design", "tool-routing", "resource-design")),
    TaxonomyEntry("agent-systems", "coding-agents", ("retrieval-policy", "grounded-generation", "code-search")),
    TaxonomyEntry("agent-systems", "tool-calling", ("function-calling", "structured-output", "permissions")),
    # === MODELS (retained) ===
    TaxonomyEntry("models", "llms", ("reasoning-models", "inference", "provider-apis")),
    TaxonomyEntry("models", "prompting", ("prompt-templates", "system-prompts", "guardrails")),
    # === DATA (retained) ===
    TaxonomyEntry("data", "ingestion", ("manifest-design", "source-curation", "provenance")),
    TaxonomyEntry("data", "chunking", ("code-chunking", "markdown-chunking", "notebook-chunking")),
    TaxonomyEntry("data", "evaluation", ("ragas", "retrieval-eval", "gold-datasets")),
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

# Suggested topics per domain/subdomain for guidance (not enforced)
SUGGESTED_TOPICS: dict[tuple[str, str], tuple[str, ...]] = {
    (entry.domain, entry.subdomain): entry.topics
    for entry in _TAXONOMY
}


def taxonomy_entries() -> tuple[TaxonomyEntry, ...]:
    return _TAXONOMY


def validate_taxonomy(domain: str, subdomain: str, topics: list[str]) -> tuple[str, str, list[str]]:
    """
    Validate taxonomy with suggested topics pattern.

    Strictly validates domain/subdomain against _TAXONOMY.
    Accepts any topics but warns for non-standard topics not in SUGGESTED_TOPICS.

    Args:
        domain: The domain category (e.g., "web-development")
        subdomain: The subdomain category (e.g., "frontend")
        topics: List of topic strings

    Returns:
        Tuple of normalized (domain, subdomain, topics)

    Raises:
        ValueError: If domain/subdomain is not in _TAXONOMY
    """
    normalized_domain = slugify(domain)
    normalized_subdomain = slugify(subdomain)
    normalized_topics = [slugify(topic) for topic in topics]

    # Strict validation for domain/subdomain
    matching = next(
        (
            entry
            for entry in _TAXONOMY
            if entry.domain == normalized_domain and entry.subdomain == normalized_subdomain
        ),
        None,
    )
    if matching is None:
        raise ValueError(f"Unsupported taxonomy path: {domain}/{subdomain}")

    # Check for non-standard topics and warn (don't raise)
    suggested_topics = SUGGESTED_TOPICS.get((normalized_domain, normalized_subdomain), ())
    non_standard = [topic for topic in normalized_topics if topic not in suggested_topics]
    if non_standard:
        logger.warning(
            f"Non-standard topics for {normalized_domain}/{normalized_subdomain}: {', '.join(non_standard)}. "
            f"Suggested topics: {', '.join(suggested_topics)}"
        )

    return normalized_domain, normalized_subdomain, normalized_topics


def get_suggested_topics(domain: str, subdomain: str) -> tuple[str, ...] | None:
    """
    Get suggested topics for a given domain/subdomain pair.

    Args:
        domain: The domain category
        subdomain: The subdomain category

    Returns:
        Tuple of suggested topics, or None if domain/subdomain not found
    """
    normalized_domain = slugify(domain)
    normalized_subdomain = slugify(subdomain)
    return SUGGESTED_TOPICS.get((normalized_domain, normalized_subdomain))


def seed_concepts() -> list[dict[str, object]]:
    concepts: list[dict[str, object]] = []
    seen_domains: set[str] = set()
    for entry in _TAXONOMY:
        if entry.domain not in seen_domains:
            seen_domains.add(entry.domain)
            concepts.append(_concept_row(ConceptKind.DOMAIN, entry.domain, None))
        subdomain_id = f"{ConceptKind.SUBDOMAIN.value}:{entry.domain}:{entry.subdomain}"
        concepts.append(_concept_row(ConceptKind.SUBDOMAIN, entry.subdomain, f"{ConceptKind.DOMAIN.value}:{entry.domain}", entry.domain))
        for topic in entry.topics:
            concepts.append(_concept_row(ConceptKind.TOPIC, topic, subdomain_id, f"{entry.domain}-{entry.subdomain}"))
    return concepts


def browse(domain: str | None = None, subdomain: str | None = None, topic: str | None = None) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    target_domain = slugify(domain) if domain else None
    target_subdomain = slugify(subdomain) if subdomain else None
    target_topic = slugify(topic) if topic else None
    for entry in _TAXONOMY:
        if target_domain and entry.domain != target_domain:
            continue
        if target_subdomain and entry.subdomain != target_subdomain:
            continue
        if target_topic and target_topic not in entry.topics:
            continue
        results.append(
            {
                "domain": entry.domain,
                "subdomain": entry.subdomain,
                "topics": list(entry.topics),
            }
        )
    return results


def _concept_row(kind: ConceptKind, name: str, parent_id: str | None, namespace: str | None = None) -> dict[str, object]:
    slug = slugify(name)
    concept_id = f"{kind.value}:{namespace}:{slug}" if namespace else f"{kind.value}:{slug}"
    aliases = [name.replace("-", " "), name.replace("-", "_")]
    return {
        "concept_id": concept_id,
        "kind": kind.value,
        "name": name,
        "slug": slug,
        "parent_id": parent_id,
        "aliases": sorted(set(aliases)),
        "search_text": f"{kind.value} {slug} {' '.join(aliases)}",
    }
