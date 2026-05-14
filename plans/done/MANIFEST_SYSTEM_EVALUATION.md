# Manifest System Evaluation

**Purpose:** Evaluate current manifest-based indexing system and propose improvements for organization, automation, and agent QoL.

**Date:** 2026-05-13

---

## Current State Analysis

### File Inventory

**Manifests (7 files, all in project root):**
| File | Size | Sources | Focus |
|------|------|---------|-------|
| `catalog_manifest.yaml` | 50 lines | 6 sources | MCP agents (GitHub URLs) |
| `combined_manifest.yaml` | 516 lines | 50+ sources | Mixed: notebooks, lancedb recipes |
| `smolagents_manifest.yaml` | ? | ? | Smolagents examples |
| `crawl4ai_manifest.yaml` | ? | ? | Crawl4AI examples |
| `adk_manifest.yaml` | ? | ? | ADK examples |
| `ldr_manifest.yaml` | ? | ? | LDR examples |
| `example_manifest.yaml` | 6 lines | 2 sources | Template/example |

**Generator Scripts (4 files, all in project root):**
| Script | Purpose |
|--------|---------|
| `generate_manifest.py` | 600+ lines, hardcoded TAXONOMY dict, FRAMEWORK_OVERRIDE |
| `gen_adk_manifest.py` | ADK-specific generation |
| `gen_combined_manifest.py` | Combined manifest generation |
| `gen_ldr_manifest.py` | LDR manifest generation |
| `batch_ingest.py` | Simple ingestion wrapper |

### Current Schema

```yaml
sources:
  - url: https://raw.githubusercontent.com/ORG/REPO/BRANCH/path/to/file.py
    vendor: string
    framework: string
    language: python | typescript | javascript
    domain: string        # Must match DomainCategory enum
    subdomain: string     # Must match TaxonomyEntry
    topics: [string, ...] # Must match TaxonomyEntry.topics
    source_kind: repo | docs | notebook
```

### Problems Identified

| Problem | Impact | Severity |
|---------|--------|----------|
| **Scattered manifests** | Root directory clutter, hard to discover | High |
| **Generator scripts in root** | Mixes ephemeral scripts with project files | High |
| **Hardcoded file lists** | Each generator has 600+ lines of hardcoded paths | Critical |
| **No standard workflow** | Unclear how to add/update sources | Medium |
| **No separation by source type** | Local paths + URLs mixed together | Medium |
| **No validation feedback** | Schema errors only surface at ingestion | Medium |
| **No version tracking** | Can't tell when sources were added/updated | Low |

---

## External Research Findings

### Continue.dev Configuration Model

**Key Insight:** Separation of context providers from documentation sources.

```yaml
# config.yaml - Continue.dev
context:
  - provider: file
  - provider: docs
    params:
      nRetrieve: 25
      useReranking: true

docs:
  - title: Nest.js
    startUrl: https://docs.nestjs.com/
    faviconUrl: https://docs.nestjs.com/favicon.ico
  - title: My Private Docs
    startUrl: http://10.2.1.2/docs
    useLocalCrawling: true
```

**Strengths:**
- Clear separation: `context` = providers, `docs` = sources
- Per-source parameters (nRetrieve, useLocalCrawling)
- Title-based naming for human readability
- Automatic config reload on save

### LlamaIndex Approach

**Key Insight:** Programmatic loaders + optional YAML settings.

- LlamaHub: 100+ data sources as Python classes
- YAML used for deployment/config settings, not source lists
- No manifest-based source organization (all programmatic)

### LangChain Document Loaders

**Key Insight:** Base class abstraction with consistent API.

```python
# Universal loader interface
class BaseLoader:
    def load(self) -> list[Document]  # All at once
    def lazy_load(self) -> Iterator[Document]  # Streaming
```

- No manifest system
- All configuration via Python code
- Blob abstraction decouples loading from parsing

---

## Recommended Improvements

### 1. Directory Reorganization

**Create dedicated directories:**

```
project/
├── manifests/                    # All manifests here
│   ├── index.yaml               # Master catalog (generated)
│   ├── sources/                 # Source manifests
│   │   ├── huggingface.yaml     # By vendor/framework
│   │   ├── lancedb.yaml
│   │   ├── agno.yaml
│   │   ├── smolagents.yaml
│   │   ├── crawl4ai.yaml
│   │   ├── adk.yaml
│   │   └── ldr.yaml
│   └── schemas/                 # Schema files
│       └── source.schema.json
│
├── scripts/                     # Automation scripts
│   ├── generate_catalog.py      # Merge all manifests
│   ├── validate_manifest.py     # Schema validation
│   ├── add_source.py            # Interactive source adder
│   ├── scan_github.py           # GitHub repo scanner
│   └── ingest_catalog.py        # Batch ingestion
│
└── src/coderag_mcp/             # Core code (unchanged)
```

**Rationale:**
- Clear separation of concerns
- Easy to discover manifests
- Scripts organized separately
- Follows Continue.dev's separation pattern

### 2. Hierarchical Manifest Schema

**Proposed new schema (inspired by Continue.dev):**

```yaml
# manifests/sources/lancedb.yaml
name: LanceDB Recipes
version: 1.0.0
vendor: lancedb
framework: lancedb
language: python
description: LanceDB vector database recipes and examples

sources:
  # Remote sources (GitHub)
  remote:
    - url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/Hybrid_search_bm25_lancedb/main.ipynb
      domain: retrieval
      subdomain: vector-databases
      topics: [hybrid-search, bm25, lancedb]
      source_kind: notebook
      trust_tier: official
    
    - url: https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/RAG_Reranking/main.ipynb
      domain: retrieval
      subdomain: reranking
      topics: [cross-encoders, result-fusion]
      source_kind: notebook
      trust_tier: official
  
  # Local sources (filesystem)
  local:
    - path: C:/Users/Jan/CLI/.MLAI/transformers_kb/notebooks-main/examples/accelerate_examples/simple_cv_example.ipynb
      domain: models
      subdomain: llms
      topics: [inference, provider-apis]
      source_kind: notebook
      trust_tier: credible
```

**Benefits:**
- Separation of remote vs local sources
- Vendor/framework metadata at top level (DRY)
- Trust tier for quality scoring
- Human-readable name and description
- Version tracking

### 3. Master Index Generation

**Script: `scripts/generate_catalog.py`**

```python
#!/usr/bin/env python3
"""
Generate master index.yaml from all source manifests.
Usage: python scripts/generate_catalog.py [--output manifests/index.yaml]
"""

from pathlib import Path
import yaml

MANIFESTS_DIR = Path("manifests/sources")

def generate_catalog():
    catalog = {"sources": [], "metadata": {"generated": datetime.now().isoformat()}}
    
    for manifest_file in MANIFESTS_DIR.glob("*.yaml"):
        manifest = yaml.safe_load(manifest_file.read_text())
        
        # Add vendor/framework from top-level metadata
        for source_type in ["remote", "local"]:
            for source in manifest.get("sources", {}).get(source_type, []):
                source["vendor"] = manifest["vendor"]
                source["framework"] = manifest["framework"]
                source["language"] = manifest["language"]
                catalog["sources"].append(source)
    
    return catalog
```

**Workflow:**
1. Edit `manifests/sources/lancedb.yaml` to add sources
2. Run `python scripts/generate_catalog.py`
3. Generated `manifests/index.yaml` is used for ingestion

### 4. Interactive Source Adder

**Script: `scripts/add_source.py`**

```python
#!/usr/bin/env python3
"""
Interactively add a new source to appropriate manifest.
Usage: python scripts/add_source.py --url https://github.com/... --vendor lancedb
"""

import argparse

def add_source(url: str, vendor: str, domain: str, subdomain: str, topics: list):
    manifest_path = Path(f"manifests/sources/{vendor}.yaml")
    
    # Load existing manifest or create new
    manifest = load_or_create_manifest(manifest_path, vendor)
    
    # Validate taxonomy
    validate_taxonomy(domain, subdomain, topics)
    
    # Add source
    source = {
        "url": url,
        "domain": domain,
        "subdomain": subdomain,
        "topics": topics,
        "source_kind": detect_source_kind(url),
        "trust_tier": "credible"  # Default
    }
    manifest["sources"]["remote"].append(source)
    
    # Save and regenerate catalog
    save_manifest(manifest_path, manifest)
    generate_catalog()
```

**Agent-friendly CLI:**
- Single command to add sources
- Auto-detect source_kind from URL/extension
- Validate taxonomy before adding
- Regenerate catalog automatically

### 5. GitHub Repository Scanner

**Script: `scripts/scan_github.py`**

```python
#!/usr/bin/env python3
"""
Scan a GitHub repository for potential source files.
Usage: python scripts/scan_github.py --repo lancedb/vectordb-recipes --pattern "**/*.ipynb"
"""

import argparse
from octocode import githubSearchCode

def scan_repo(repo: str, pattern: str, vendor: str):
    results = githubSearchCode(
        queries=[{
            "id": "scan",
            "owner": repo.split("/")[0],
            "repo": repo.split("/")[1],
            "keywordsToSearch": [pattern],
            "match": "path"
        }]
    )
    
    # Generate manifest entries
    for file in results["files"]:
        print(f"- url: https://raw.githubusercontent.com/{repo}/main/{file}")
        print(f"  domain: ?  # TODO: classify")
        print(f"  subdomain: ?")
        print(f"  topics: []")
```

**Benefits:**
- Discover new sources from GitHub repos
- Generate skeleton manifest entries
- Manual classification still required (domain/subdomain/topics)

### 6. Schema Validation

**File: `manifests/schemas/source.schema.json`**

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "required": ["name", "version", "vendor", "framework", "language", "sources"],
  "properties": {
    "name": {"type": "string"},
    "version": {"type": "string"},
    "vendor": {"type": "string"},
    "framework": {"type": "string"},
    "language": {"enum": ["python", "typescript", "javascript", "rust", "go"]},
    "sources": {
      "type": "object",
      "properties": {
        "remote": {"type": "array", "items": {"$ref": "#/definitions/source"}},
        "local": {"type": "array", "items": {"$ref": "#/definitions/source"}}
      }
    }
  },
  "definitions": {
    "source": {
      "type": "object",
      "required": ["domain", "subdomain", "topics", "source_kind"],
      "properties": {
        "url": {"type": "string", "format": "uri"},
        "path": {"type": "string"},
        "domain": {"enum": ["retrieval", "agent-systems", "models", "data", ...]},
        "subdomain": {"type": "string"},
        "topics": {"type": "array", "items": {"type": "string"}},
        "source_kind": {"enum": ["repo", "docs", "notebook"]},
        "trust_tier": {"enum": ["official", "credible", "community"]}
      }
    }
  }
}
```

**Script: `scripts/validate_manifest.py`**

```python
#!/usr/bin/env python3
"""Validate all manifests against schema."""

import jsonschema
import yaml

def validate_all_manifests():
    schema = json.load(open("manifests/schemas/source.schema.json"))
    
    for manifest_file in Path("manifests/sources").glob("*.yaml"):
        manifest = yaml.safe_load(manifest_file.read_text())
        try:
            jsonschema.validate(manifest, schema)
            print(f"✓ {manifest_file.name}")
        except jsonschema.ValidationError as e:
            print(f"✗ {manifest_file.name}: {e.message}")
```

---

## Implementation Priority

### Phase 1: Directory Structure (Immediate)

1. Create `manifests/` directory
2. Create `manifests/sources/` subdirectory
3. Create `manifests/schemas/` subdirectory
4. Create `scripts/` directory
5. Move existing manifests to `manifests/sources/`
6. Move generator scripts to `scripts/`

**Effort:** Low - file moves, no code changes

### Phase 2: Schema Definition (Medium Term)

1. Create `source.schema.json`
2. Create `validate_manifest.py` script
3. Validate existing manifests
4. Fix any validation errors

**Effort:** Medium - schema design, validation logic

### Phase 3: Automation Scripts (Medium Term)

1. Create `generate_catalog.py` (merge all manifests)
2. Create `add_source.py` (interactive adder)
3. Create `scan_github.py` (repository scanner)
4. Update `batch_ingest.py` to use generated catalog

**Effort:** Medium - script development

### Phase 4: Workflow Documentation (Final)

1. Document workflow in README
2. Add CLI examples for agents
3. Create template manifests
4. Add CI check for manifest validation

**Effort:** Low - documentation only

---

## Agent QoL Improvements

### Before (Current State)

```bash
# Adding a new source requires:
1. Manually editing combined_manifest.yaml (516 lines)
2. Finding correct domain/subdomain from TAXONOMY_ENHANCEMENT.md
3. Running batch_ingest.py
4. No validation until ingestion fails
```

### After (Proposed State)

```bash
# Adding a new source:
python scripts/add_source.py \
  --url https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/new_example.ipynb \
  --vendor lancedb \
  --domain retrieval \
  --subdomain vector-databases \
  --topics hybrid-search, bm25

# Auto-generates catalog:
python scripts/generate_catalog.py

# Validate before ingestion:
python scripts/validate_manifest.py

# Ingest:
python scripts/ingest_catalog.py --manifest manifests/index.yaml
```

**Benefits:**
- Single command to add sources
- Validation feedback before ingestion
- Clear error messages
- Catalog auto-regeneration
- No manual file editing

---

## Comparison with External Systems

| Feature | codeRAG (Current) | codeRAG (Proposed) | Continue.dev | LlamaIndex |
|---------|-------------------|-------------------|--------------|------------|
| Manifest organization | Root directory | Dedicated `manifests/` | config.yaml | None |
| Source separation | No | Yes (remote/local) | Yes (docs array) | Programmatic |
| Schema validation | None | JSON Schema | Implicit | None |
| Add source workflow | Manual edit | CLI script | Edit config | Python code |
| Catalog generation | Hardcoded scripts | Auto-generated | None | None |
| Trust tier | In manifest | In manifest | None | None |

---

## Conclusion

**Current manifest system is functional but lacks organization and automation.**

**Recommended Actions:**
1. **Immediate:** Create directory structure (`manifests/`, `scripts/`), move files
2. **Medium-term:** Implement schema validation and automation scripts
3. **Long-term:** Add GitHub scanner and interactive source adder

**Expected Outcome:**
- Clean project root (no manifest clutter)
- Single CLI workflow for adding sources
- Validation feedback before ingestion
- Auto-generated catalog from source manifests
- Agent-friendly automation scripts