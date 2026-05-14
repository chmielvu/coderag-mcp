# codeRAG Manifest System Design

**Purpose:** Comprehensive design for a structured document indexing and source catalog system, informed by established patterns from Backstage, Continue.dev, llms.txt, Helm, and RAG best practices.

**Date:** 2026-05-13

---

## Research Synthesis

### Established Patterns Analyzed

| System | Pattern | Applicable to codeRAG |
|--------|---------|----------------------|
| **Backstage catalog-info.yaml** | Envelope structure (kind, apiVersion, metadata, spec) | ✓ Entity classification |
| **Continue.dev config.yaml** | Separation of providers from sources; per-source params | ✓ Vendor metadata separation |
| **llms.txt** | Markdown hierarchy (H1 → blockquote → sections → file lists) | ✓ Human-readable navigation |
| **Helm index.yaml** | Package metadata + generated URLs + versioning | ✓ Auto-generated catalog |
| **Orkes RAG** | Index workflow + Search workflow separation | ✓ Clear ingestion phases |

### Key Design Principles Extracted

**1. Envelope Pattern (Backstage)**
```yaml
apiVersion: coderag.io/v1
kind: SourceCatalog
metadata:
  name: lancedb-recipes
  description: LanceDB vector database examples
spec:
  # Domain-specific data
```
- Clear structure for parsers
- Versioning for format evolution
- Kind-based classification

**2. Provider-Source Separation (Continue.dev)**
```yaml
# Providers configured separately
context:
  - provider: docs
    params:
      nRetrieve: 25

# Sources defined independently
docs:
  - title: LanceDB Docs
    startUrl: https://lancedb.github.io/lancedb/
```
- DRY: vendor/framework at provider level
- Per-source override capability
- Easy to add new sources

**3. Human-Readable Navigation (llms.txt)**
```markdown
# LanceDB Recipes
> Vector database examples for LanceDB hybrid search and RAG

## Optional
- [Hybrid Search](https://...): BM25 + vector fusion
- [GraphRAG](https://...): Knowledge graph integration
```
- Blockquote for quick context
- Sections with hyperlinks + notes
- Optional/Required distinction

**4. Generated Catalog (Helm)**
```yaml
# Auto-generated from source manifests
apiVersion: v1
entries:
  lancedb-hybrid:
    - name: hybrid-search
      version: 1.0.0
      urls:
        - https://raw.githubusercontent.com/...
      created: 2026-05-13
```
- Index file = aggregation of entries
- Version tracking
- Timestamps for freshness

---

## Proposed Architecture

### Three-Tier Manifest System

```
┌─────────────────────────────────────────────────────────────┐
│                    MANIFEST ARCHITECTURE                     │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│   TIER 1: Collection Manifests (Human-Editable)             │
│   ┌─────────────────────────────────────────────────┐       │
│   │ manifests/collections/lancedb.yaml              │       │
│   │ - Vendor/framework metadata (DRY)                │       │
│   │ - Source list with domain/subdomain/topics       │       │
│   │ - Per-source overrides                           │       │
│   └─────────────────────────────────────────────────┘       │
│                                                             │
│   TIER 2: Generated Catalog (Machine-Generated)             │
│   ┌─────────────────────────────────────────────────┐       │
│   │ manifests/catalog.yaml (index)                   │       │
│   │ - Aggregated sources from all collections        │       │
│   │ - Resolved metadata (vendor + domain merged)     │       │
│   │ - Timestamps, checksums, version tracking        │       │
│   └─────────────────────────────────────────────────┘       │
│                                                             │
│   TIER 3: Schema & Validation (Enforcement)                 │
│   ┌─────────────────────────────────────────────────┐       │
│   │ manifests/schemas/collection.schema.json         │       │
│   │ - JSON Schema for validation                     │       │
│   │ - Taxonomy constraints (domain/subdomain)        │       │
│   │ - Required fields, enums, patterns               │       │
│   └─────────────────────────────────────────────────┘       │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Directory Structure

```
project/
│
├── manifests/                           # All manifest-related files
│   │
│   ├── catalog.yaml                     # GENERATED - master index
│   ├── catalog.lock.yaml                # GENERATED - checksums/versions
│   │
│   ├── collections/                     # HUMAN-EDITABLE - source manifests
│   │   │
│   │   ├── huggingface.yaml             # By vendor/framework
│   │   ├── lancedb.yaml
│   │   ├── agno.yaml                    # MCP agents
│   │   ├── smolagents.yaml
│   │   ├── crawl4ai.yaml
│   │   ├── adk.yaml
│   │   ├── ldr.yaml
│   │   └── custom.yaml                  # User-added sources
│   │
│   ├── schemas/                         # VALIDATION schemas
│   │   ├── collection.schema.json       # Collection manifest schema
│   │   ├── source.schema.json           # Source entry schema
│   │   └── taxonomy.schema.json         # Taxonomy constraints
│   │
│   └── templates/                       # TEMPLATE files
│       ├── collection.template.yaml     # New collection template
│       └── source.template.yaml         # Single source template
│
├── scripts/                             # AUTOMATION scripts
│   │
│   ├── catalog/                         # Catalog management
│   │   ├── generate_catalog.py          # Merge collections → catalog.yaml
│   │   ├── validate_manifests.py        # Schema validation
│   │   ├── lock_catalog.py              # Generate checksums
│   │   └── diff_catalog.py              # Compare catalog versions
│   │
│   ├── sources/                         # Source management
│   │   ├── add_source.py                # Interactive source adder
│   │   ├── scan_github.py               # GitHub repository scanner
│   │   ├── import_manifest.py           # Import old manifests
│   │   └── batch_sources.py             # Bulk source operations
│   │
│   ├── taxonomy/                        # Taxonomy management
│   │   ├── list_taxonomy.py             # Show available domains
│   │   ├── suggest_topics.py            # Topic suggestions for domain
│   │   └── validate_taxonomy.py         # Taxonomy constraint check
│   │
│   └── ingest/                          # Ingestion workflows
│       ├── ingest_catalog.py            # Full catalog ingestion
│       ├── ingest_collection.py         # Single collection ingestion
│       └── ingest_source.py             # Single source ingestion
│
└── src/coderag_mcp/                     # Core MCP server code
```

---

## Schema Definitions

### Collection Manifest Schema

```yaml
# manifests/collections/lancedb.yaml
apiVersion: coderag.io/v1
kind: Collection
metadata:
  name: lancedb-recipes
  displayName: LanceDB Vector Database Recipes
  description: |
    LanceDB is a serverless vector database for AI applications.
    This collection includes examples for hybrid search, RAG, and
    GraphRAG patterns using LanceDB.
  labels:
    vendor: lancedb
    framework: lancedb
    language: python
    category: vector-databases
  annotations:
    coderag.io/trust-tier: official
    coderag.io/last-updated: "2026-05-13"
    github.com/repo: lancedb/vectordb-recipes

spec:
  # Default values for sources in this collection
  defaults:
    vendor: lancedb
    framework: lancedb
    language: python
    trust_tier: official
    source_kind: notebook
  
  # Source definitions
  sources:
    # Group 1: Hybrid Search
    - name: hybrid-search-bm25
      url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/Hybrid_search_bm25_lancedb/main.ipynb
      domain: retrieval
      subdomain: vector-databases
      topics: [hybrid-search, bm25, lancedb, result-fusion]
      description: BM25 + vector search fusion in LanceDB
    
    - name: built-in-hybrid
      url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/Inbuilt-Hybrid-Search/Inbuilt_Hybrid_Search_with_LanceDB.ipynb
      domain: retrieval
      subdomain: vector-databases
      topics: [hybrid-search, lancedb, semantic-search]
    
    # Group 2: RAG Patterns
    - name: rag-reranking
      url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/RAG_Reranking/main.ipynb
      domain: retrieval
      subdomain: reranking
      topics: [cross-encoders, result-fusion, rag]
    
    - name: rag-on-pdf
      url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/RAG-On-PDF/main.ipynb
      domain: retrieval
      subdomain: rag
      topics: [pdf-processing, chunking, citation-grounding]
    
    # Group 3: Advanced Patterns
    - name: graphrag
      url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/Graphrag/main.ipynb
      domain: retrieval
      subdomain: rag
      topics: [graphrag, knowledge-graph, citation-grounding]
      # Override defaults
      trust_tier: community
    
    # Local sources (different structure)
    - name: local-embeddings-example
      path: C:/Users/Jan/CLI/.MLAI/transformers_kb/clip-example.ipynb
      domain: retrieval
      subdomain: embeddings
      topics: [clip, semantic-search, multimodal]
      source_kind: notebook
      trust_tier: credible
```

### JSON Schema for Collection

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "$id": "https://coderag.io/schemas/collection.schema.json",
  "title": "codeRAG Collection Manifest",
  "description": "A collection of code examples and documentation sources for a specific vendor/framework",
  "type": "object",
  "required": ["apiVersion", "kind", "metadata", "spec"],
  "properties": {
    "apiVersion": {
      "type": "string",
      "enum": ["coderag.io/v1", "coderag.io/v1alpha1"],
      "description": "API version for schema compatibility"
    },
    "kind": {
      "type": "string",
      "enum": ["Collection"],
      "description": "Entity type"
    },
    "metadata": {
      "type": "object",
      "required": ["name"],
      "properties": {
        "name": {
          "type": "string",
          "pattern": "^[a-z0-9-]+$",
          "maxLength": 63,
          "description": "Unique collection identifier"
        },
        "displayName": {
          "type": "string",
          "description": "Human-readable collection name"
        },
        "description": {
          "type": "string",
          "description": "Collection overview"
        },
        "labels": {
          "type": "object",
          "properties": {
            "vendor": {"type": "string"},
            "framework": {"type": "string"},
            "language": {"type": "string"},
            "category": {"type": "string"}
          }
        },
        "annotations": {
          "type": "object",
          "additionalProperties": {"type": "string"}
        }
      }
    },
    "spec": {
      "type": "object",
      "required": ["sources"],
      "properties": {
        "defaults": {
          "type": "object",
          "description": "Default values applied to all sources",
          "properties": {
            "vendor": {"type": "string"},
            "framework": {"type": "string"},
            "language": {"type": "string"},
            "trust_tier": {"type": "string"},
            "source_kind": {"type": "string"}
          }
        },
        "sources": {
          "type": "array",
          "items": {"$ref": "#/definitions/source"}
        }
      }
    }
  },
  "definitions": {
    "source": {
      "type": "object",
      "required": ["name", "domain", "subdomain", "topics"],
      "oneOf": [
        {"required": ["url"]},
        {"required": ["path"]}
      ],
      "properties": {
        "name": {
          "type": "string",
          "pattern": "^[a-z0-9-]+$",
          "description": "Source identifier"
        },
        "url": {
          "type": "string",
          "format": "uri",
          "description": "Remote source URL (GitHub raw, etc.)"
        },
        "path": {
          "type": "string",
          "description": "Local filesystem path"
        },
        "domain": {
          "type": "string",
          "enum": [
            "retrieval", "agent-systems", "models", "data",
            "web-development", "data-science", "testing",
            "devops", "languages", "security", "mobile", "api-design"
          ],
          "description": "Top-level taxonomy domain"
        },
        "subdomain": {
          "type": "string",
          "description": "Second-level taxonomy subdomain"
        },
        "topics": {
          "type": "array",
          "items": {"type": "string"},
          "minItems": 1,
          "description": "Topic tags for filtering"
        },
        "description": {
          "type": "string",
          "description": "Source-specific description"
        },
        "source_kind": {
          "type": "string",
          "enum": ["repo", "docs", "notebook", "cookbook", "tutorial"],
          "default": "repo"
        },
        "trust_tier": {
          "type": "string",
          "enum": ["official", "credible", "community", "experimental"],
          "default": "credible"
        }
      }
    }
  }
}
```

### Generated Catalog Schema

```yaml
# manifests/catalog.yaml (auto-generated)
apiVersion: coderag.io/v1
kind: Catalog
metadata:
  generatedAt: "2026-05-13T14:30:00Z"
  generatorVersion: "1.0.0"
  collectionCount: 7
  sourceCount: 127
checksums:
  collections:
    huggingface: sha256:abc123...
    lancedb: sha256:def456...
    agno: sha256:789abc...

entries:
  # Each entry = source with resolved metadata
  - id: lancedb-hybrid-search-bm25
    collection: lancedb
    name: hybrid-search-bm25
    url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/Hybrid_search_bm25_lancedb/main.ipynb
    
    # Resolved metadata (defaults + overrides)
    vendor: lancedb
    framework: lancedb
    language: python
    domain: retrieval
    subdomain: vector-databases
    topics: [hybrid-search, bm25, lancedb, result-fusion]
    source_kind: notebook
    trust_tier: official
    
    # Generated fields
    description: BM25 + vector search fusion in LanceDB
    addedAt: "2026-05-13"
    checksum: sha256:xyz789...
    
  - id: lancedb-graphrag
    collection: lancedb
    name: graphrag
    url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/Graphrag/main.ipynb
    vendor: lancedb
    framework: lancedb
    language: python
    domain: retrieval
    subdomain: rag
    topics: [graphrag, knowledge-graph, citation-grounding]
    source_kind: notebook
    trust_tier: community  # Override from source
    addedAt: "2026-05-13"
    checksum: sha256:ghi012...
```

---

## Workflow Design

### Phase 1: Collection Authoring

**Human Workflow:**

```
Developer wants to add sources for a new framework
↓
1. Create manifests/collections/new-framework.yaml
2. Define metadata (name, vendor, framework, language)
3. Set defaults (trust_tier, source_kind)
4. Add sources with domain/subdomain/topics
↓
5. Run: python scripts/catalog/validate_manifests.py
6. Fix validation errors (if any)
↓
7. Run: python scripts/catalog/generate_catalog.py
8. Catalog updated automatically
```

**Agent Workflow (CLI-based):**

```bash
# Single command to add a source
python scripts/sources/add_source.py \
  --collection lancedb \
  --name new-hybrid-example \
  --url https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/NewExample.ipynb \
  --domain retrieval \
  --subdomain vector-databases \
  --topics "hybrid-search, bm25" \
  --description "New hybrid search example"

# Auto-validates, generates catalog, shows errors if any
```

### Phase 2: Catalog Generation

**Script: `scripts/catalog/generate_catalog.py`**

```python
"""
Generate manifests/catalog.yaml from all collection manifests.

Algorithm:
1. Load all manifests/collections/*.yaml
2. Validate each collection against schema
3. Merge sources with defaults (DRY resolution)
4. Generate unique IDs (collection-name format)
5. Calculate checksums for integrity
6. Write manifests/catalog.yaml
"""

def generate_catalog():
    catalog = {
        "apiVersion": "coderag.io/v1",
        "kind": "Catalog",
        "metadata": {
            "generatedAt": datetime.utcnow().isoformat(),
            "generatorVersion": __version__,
        },
        "entries": []
    }
    
    for collection_file in COLLECTIONS_DIR.glob("*.yaml"):
        collection = yaml.safe_load(collection_file.read_text())
        validate_collection(collection)
        
        defaults = collection["spec"].get("defaults", {})
        collection_name = collection["metadata"]["name"]
        
        for source in collection["spec"]["sources"]:
            entry = resolve_source(source, defaults, collection_name)
            entry["id"] = f"{collection_name}-{source['name']}"
            catalog["entries"].append(entry)
    
    # Sort by domain/subdomain for predictable order
    catalog["entries"].sort(key=lambda e: (e["domain"], e["subdomain"]))
    
    write_catalog(catalog)
```

### Phase 3: Ingestion

**Script: `scripts/ingest/ingest_catalog.py`**

```python
"""
Ingest catalog into LanceDB.

Workflow (following Orkes RAG pattern):
1. Load catalog.yaml
2. For each entry:
   a. Fetch content (URL or path)
   b. Parse (text_processing.parse_* based on source_kind)
   c. Generate embeddings (Voyage embed_texts)
   d. Upsert into LanceDB (ExampleRecord)
3. Track progress, handle failures
"""

def ingest_catalog(catalog_path: str):
    catalog = yaml.safe_load(Path(catalog_path).read_text())
    
    for entry in catalog["entries"]:
        try:
            content = fetch_content(entry)
            parsed = parse_content(content, entry["source_kind"])
            
            embedding = embedder.embed_texts([parsed.content])
            
            record = ExampleRecord(
                id=entry["id"],
                title=entry.get("description", entry["name"]),
                source_url=entry.get("url", entry.get("path")),
                framework=entry["framework"],
                language=entry["language"],
                domain=entry["domain"],
                subdomain=entry["subdomain"],
                topics=entry["topics"],
                content=parsed.content,
                summary_vector=embedding[0],
            )
            
            store.upsert_examples([record])
            log_success(entry["id"])
        except Exception as e:
            log_failure(entry["id"], str(e))
```

---

## Agent QoL Design

### CLI Interface Design

**Inspired by Helm's CLI patterns:**

```bash
# List available collections
coderag-manifest list collections

# List sources in a collection
coderag-manifest list sources --collection lancedb

# Show taxonomy domains/subdomains
coderag-manifest taxonomy domains
coderag-manifest taxonomy subdomains --domain retrieval
coderag-manifest taxonomy topics --domain retrieval --subdomain vector-databases

# Add a source
coderag-manifest add source \
  --collection lancedb \
  --name my-example \
  --url https://... \
  --domain retrieval \
  --subdomain vector-databases \
  --topics "hybrid-search, semantic-search"

# Validate all manifests
coderag-manifest validate

# Generate catalog
coderag-manifest generate

# Scan GitHub for potential sources
coderag-manifest scan github \
  --repo lancedb/vectordb-recipes \
  --pattern "**/*.ipynb"

# Import old manifest
coderag-manifest import \
  --file combined_manifest.yaml \
  --collection combined

# Ingest catalog
coderag-manifest ingest --catalog manifests/catalog.yaml
```

### Interactive Source Adder

**Script: `scripts/sources/add_source.py`**

```python
"""
Interactive source addition with validation.

Features:
1. Auto-detect source_kind from URL/path
2. Suggest topics based on domain/subdomain
3. Validate taxonomy before adding
4. Auto-regenerate catalog
5. Show diff of changes
"""

def add_source(
    collection: str,
    name: str,
    url: str | None = None,
    path: str | None = None,
    domain: str,
    subdomain: str,
    topics: str,  # comma-separated
    description: str | None = None,
    trust_tier: str = "credible",
):
    # 1. Validate taxonomy
    validate_taxonomy(domain, subdomain, topics.split(","))
    
    # 2. Auto-detect source_kind
    source_kind = detect_source_kind(url or path)
    
    # 3. Load collection
    collection_path = COLLECTIONS_DIR / f"{collection}.yaml"
    if not collection_path.exists():
        raise ValueError(f"Collection '{collection}' not found")
    
    collection_data = yaml.safe_load(collection_path.read_text())
    
    # 4. Check for duplicate names
    existing_names = [s["name"] for s in collection_data["spec"]["sources"]]
    if name in existing_names:
        raise ValueError(f"Source '{name}' already exists in collection")
    
    # 5. Add source
    source = {
        "name": name,
        "domain": domain,
        "subdomain": subdomain,
        "topics": topics.split(","),
        "source_kind": source_kind,
        "trust_tier": trust_tier,
    }
    if url:
        source["url"] = url
    if path:
        source["path"] = path
    if description:
        source["description"] = description
    
    collection_data["spec"]["sources"].append(source)
    
    # 6. Validate and save
    validate_collection(collection_data)
    collection_path.write_text(yaml.dump(collection_data))
    
    # 7. Regenerate catalog
    generate_catalog()
    
    # 8. Show diff
    print(f"Added source '{name}' to collection '{collection}'")
    print(f"  Domain: {domain}/{subdomain}")
    print(f"  Topics: {topics}")
    print(f"  Source kind: {source_kind}")
    print(f"Catalog regenerated successfully")
```

### GitHub Scanner

**Script: `scripts/sources/scan_github.py`**

```python
"""
Scan a GitHub repository for potential source files.

Output: YAML snippet for manual review/classification
"""

def scan_github(repo: str, pattern: str = "**/*.ipynb"):
    files = github_list_files(repo, pattern)
    
    print("# Potential sources from", repo)
    print("# Copy and classify domains/subdomains/topics")
    print()
    
    for file in files:
        url = f"https://raw.githubusercontent.com/{repo}/main/{file}"
        print(f"- name: {slugify(file)}")
        print(f"  url: {url}")
        print(f"  domain: ???  # TODO: classify")
        print(f"  subdomain: ???")
        print(f"  topics: []")
        print()
```

---

## Migration Plan

### Phase 1: Create Structure (Immediate)

**Tasks:**
1. Create `manifests/` directory
2. Create `manifests/collections/` subdirectory
3. Create `manifests/schemas/` subdirectory
4. Create `manifests/templates/` subdirectory
5. Create `scripts/` directory with subdirectories
6. Copy existing manifests to `manifests/collections/`

**No code changes required.**

### Phase 2: Define Schemas (Week 1)

**Tasks:**
1. Write `collection.schema.json`
2. Write `source.schema.json`
3. Write `taxonomy.schema.json`
4. Create `scripts/catalog/validate_manifests.py`
5. Validate existing manifests, fix errors

### Phase 3: Convert Existing Manifests (Week 1)

**Tasks:**
1. Convert `combined_manifest.yaml` → multiple collection manifests
2. Convert `catalog_manifest.yaml` → `manifests/collections/agno.yaml`
3. Convert other manifests to collection format
4. Update metadata, add descriptions

**Example conversion:**

```yaml
# OLD: combined_manifest.yaml (516 lines)
sources:
  - path: C:/Users/Jan/CLI/.MLAI/transformers_kb/notebooks-main/examples/accelerate_examples/simple_cv_example.ipynb
    vendor: huggingface
    framework: transformers
    language: python
    domain: models
    subdomain: llms
    topics: [inference, provider-apis]
    source_kind: notebook

# NEW: manifests/collections/huggingface.yaml
apiVersion: coderag.io/v1
kind: Collection
metadata:
  name: huggingface-transformers
  displayName: Hugging Face Transformers Examples
  description: Transformers library examples and notebooks
  labels:
    vendor: huggingface
    framework: transformers
    language: python
spec:
  defaults:
    vendor: huggingface
    framework: transformers
    language: python
    trust_tier: official
    source_kind: notebook
  sources:
    - name: simple-cv-example
      path: C:/Users/Jan/CLI/.MLAI/transformers_kb/notebooks-main/examples/accelerate_examples/simple_cv_example.ipynb
      domain: models
      subdomain: llms
      topics: [inference, provider-apis]
```

### Phase 4: Implement Automation Scripts (Week 2)

**Tasks:**
1. `scripts/catalog/generate_catalog.py`
2. `scripts/sources/add_source.py`
3. `scripts/sources/scan_github.py`
4. `scripts/ingest/ingest_catalog.py`
5. `scripts/taxonomy/list_taxonomy.py`

### Phase 5: Update CLI Entry Point (Week 2)

**Tasks:**
1. Create `scripts/cli.py` (unified CLI interface)
2. Add to pyproject.toml as entry point
3. Document in README

---

## Design Decisions Summary

| Decision | Reasoning |
|----------|-----------|
| **Envelope structure (apiVersion, kind, metadata, spec)** | Backstage pattern - enables versioning, parser routing, standard metadata |
| **Collection-based organization** | DRY principle - vendor/framework at collection level, sources inherit |
| **Remote vs Local source distinction** | Different validation, different fetch mechanisms, clear in schema |
| **Trust tier field** | Quality filtering - official docs ranked higher than community snippets |
| **Generated catalog with checksums** | Helm pattern - integrity verification, version tracking |
| **JSON Schema validation** | Industry standard - catches errors before ingestion |
| **CLI-based workflow** | Helm pattern - agents can add sources programmatically |
| **Separate scripts directory** | Organization - ephemeral scripts don't clutter project root |

---

## Comparison with Existing Systems

| Feature | codeRAG (Proposed) | Backstage | Continue.dev | Helm |
|---------|--------------------|-----------|--------------|------|
| **Manifest format** | YAML (Envelope) | YAML (Envelope) | YAML | YAML (Index) |
| **Entity types** | Collection, Catalog | Component, API, etc. | docs array | Chart |
| **Metadata fields** | name, labels, annotations | name, labels, annotations | title, startUrl | name, version |
| **Validation** | JSON Schema | Processor validation | Implicit | None |
| **Versioning** | apiVersion | apiVersion | None | version |
| **Generation** | Auto-generated catalog | Processors | None | helm repo index |
| **CLI workflow** | coderag-manifest CLI | backstage-cli | Manual edit | helm CLI |

---

## Conclusion

**This design combines the best patterns from established systems:**

- **Backstage's envelope structure** for clear parsing and versioning
- **Continue.dev's provider-source separation** for DRY metadata
- **llms.txt's human-readable navigation** for discoverability
- **Helm's generated catalog** for integrity and automation
- **Orkes RAG's workflow separation** for clear ingestion phases

**Key benefits:**
1. Clean project organization (manifests/, scripts/ directories)
2. Schema validation catches errors before ingestion
3. CLI-based workflow for agent automation
4. DRY metadata through collection-level defaults
5. Generated catalog with checksums for integrity
6. Clear separation of remote and local sources