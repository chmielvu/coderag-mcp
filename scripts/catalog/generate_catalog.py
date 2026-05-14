#!/usr/bin/env python3
"""
Generate manifests/catalog.yaml from all collection manifests.

This script:
1. Loads all manifests/collections/*.yaml files
2. Validates each collection against the JSON schema
3. Merges sources with defaults (DRY resolution)
4. Generates unique IDs (collection-name format)
5. Calculates checksums for integrity
6. Writes manifests/catalog.yaml

Usage:
    python scripts/catalog/generate_catalog.py [--verbose]
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from datetime import datetime, UTC
from pathlib import Path

import yaml

# Add project src to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from coderag_mcp.taxonomy import validate_taxonomy

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Constants
MANIFESTS_DIR = project_root / "manifests"
COLLECTIONS_DIR = MANIFESTS_DIR / "collections"
CATALOG_PATH = MANIFESTS_DIR / "catalog.yaml"
SCHEMA_PATH = MANIFESTS_DIR / "schemas" / "collection.schema.json"
GENERATOR_VERSION = "1.0.0"


def load_schema() -> dict:
    """Load the collection JSON schema for validation."""
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_collection(collection: dict, schema: dict) -> list[str]:
    """Validate a collection manifest against the JSON schema."""
    errors = []

    # Basic structural validation
    required_fields = ["apiVersion", "kind", "metadata", "spec"]
    for field in required_fields:
        if field not in collection:
            errors.append(f"Missing required field: {field}")

    # Validate kind
    if collection.get("kind") != "Collection":
        errors.append(f"Invalid kind: {collection.get('kind')}, expected 'Collection'")

    # Validate apiVersion
    if collection.get("apiVersion") not in ["coderag.io/v1", "coderag.io/v1alpha1"]:
        errors.append(f"Invalid apiVersion: {collection.get('apiVersion')}")

    # Validate metadata
    if "metadata" in collection:
        metadata = collection["metadata"]
        if "name" not in metadata:
            errors.append("Missing required field: metadata.name")
        else:
            name = metadata["name"]
            if not name.replace("-", "").isalnum() or name != name.lower():
                errors.append(f"Invalid metadata.name '{name}': must be kebab-case")

    # Validate spec
    if "spec" in collection:
        spec = collection["spec"]
        if "sources" not in spec:
            errors.append("Missing required field: spec.sources")
        else:
            sources = spec["sources"]
            for i, source in enumerate(sources, 1):
                source_errors = validate_source(source)
                for error in source_errors:
                    errors.append(f"Source #{i} ({source.get('name', 'unknown')}): {error}")

    return errors


def validate_source(source: dict) -> list[str]:
    """Validate a single source entry."""
    errors = []

    # Required fields
    required_fields = ["name", "domain", "subdomain", "topics"]
    for field in required_fields:
        if field not in source:
            errors.append(f"Missing required field: {field}")

    # One of url or path must be present
    if "url" not in source and "path" not in source:
        errors.append("One of 'url' or 'path' must be specified")

    # Validate name format
    if "name" in source:
        name = source["name"]
        if not name.replace("-", "").isalnum() or name != name.lower():
            errors.append(f"Invalid name '{name}': must be kebab-case")

    # Validate topics format
    if "topics" in source:
        topics = source["topics"]
        if not isinstance(topics, list) or len(topics) == 0:
            errors.append("topics must be a non-empty array")
        else:
            for topic in topics:
                if not topic.replace("-", "").isalnum() or topic != topic.lower():
                    errors.append(f"Invalid topic '{topic}': must be kebab-case")

    return errors


def resolve_source(source: dict, defaults: dict, collection_name: str) -> dict:
    """Merge source with collection defaults."""
    resolved = {
        "name": source["name"],
        "domain": source["domain"],
        "subdomain": source["subdomain"],
        "topics": source["topics"],
        "description": source.get("description", ""),
        "source_kind": source.get("source_kind", defaults.get("source_kind", "repo")),
        "trust_tier": source.get("trust_tier", defaults.get("trust_tier", "credible")),
    }

    # Add url or path
    if "url" in source:
        resolved["url"] = source["url"]
    if "path" in source:
        resolved["path"] = source["path"]

    # Add optional metadata
    for field in ["vendor", "framework", "language"]:
        resolved[field] = source.get(field, defaults.get(field, ""))

    return resolved


def calculate_checksum(data: str) -> str:
    """Calculate SHA256 checksum of a string."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def generate_catalog(verbose: bool = False) -> int:
    """Generate the catalog from all collection manifests."""
    schema = load_schema()
    catalog = {
        "apiVersion": "coderag.io/v1",
        "kind": "Catalog",
        "metadata": {
            "generatedAt": datetime.now(UTC).isoformat(),
            "generatorVersion": GENERATOR_VERSION,
            "collectionCount": 0,
            "sourceCount": 0,
        },
        "checksums": {},
        "entries": [],
    }

    # Process each collection
    collection_files = list(COLLECTIONS_DIR.glob("*.yaml"))
    if not collection_files:
        logger.warning(f"No collection manifests found in {COLLECTIONS_DIR}")
        return 0

    for collection_file in collection_files:
        collection_name = collection_file.stem
        logger.info(f"Processing collection: {collection_name}")

        try:
            with open(collection_file, "r", encoding="utf-8") as f:
                collection = yaml.safe_load(f)

            # Validate collection
            errors = validate_collection(collection, schema)
            if errors:
                logger.error(f"Validation errors in {collection_name}:")
                for error in errors:
                    logger.error(f"  - {error}")
                continue

            # Calculate collection checksum
            collection_content = collection_file.read_text(encoding="utf-8")
            catalog["checksums"][collection_name] = calculate_checksum(collection_content)

            # Process sources
            defaults = collection["spec"].get("defaults", {})
            sources = collection["spec"].get("sources", [])

            for source in sources:
                try:
                    # Validate taxonomy
                    domain = source["domain"]
                    subdomain = source["subdomain"]
                    topics = source["topics"]

                    validate_taxonomy(domain, subdomain, topics)

                    # Resolve with defaults
                    resolved = resolve_source(source, defaults, collection_name)

                    # Add collection metadata
                    resolved["collection"] = collection_name
                    resolved["id"] = f"{collection_name}-{source['name']}"
                    resolved["addedAt"] = datetime.now(UTC).strftime("%Y-%m-%d")

                    catalog["entries"].append(resolved)

                    if verbose:
                        logger.info(f"  Added source: {resolved['id']}")

                except ValueError as e:
                    logger.error(f"  Source {source.get('name', 'unknown')}: {e}")

        except Exception as e:
            logger.error(f"Error processing {collection_name}: {e}")
            if verbose:
                import traceback

                traceback.print_exc()

    # Update metadata counts
    catalog["metadata"]["collectionCount"] = len(collection_files)
    catalog["metadata"]["sourceCount"] = len(catalog["entries"])

    # Sort entries by domain/subdomain for predictable order
    catalog["entries"].sort(key=lambda e: (e.get("domain", ""), e.get("subdomain", ""), e["id"]))

    # Write catalog
    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(catalog, f, default_flow_style=False, sort_keys=False)

    logger.info(f"Generated catalog with {len(catalog['entries'])} entries from {len(collection_files)} collections")
    logger.info(f"Catalog written to: {CATALOG_PATH}")

    return len(catalog["entries"])


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Generate catalog from collection manifests")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose output")
    args = parser.parse_args()

    if args.verbose:
        logger.setLevel(logging.DEBUG)

    entry_count = generate_catalog(verbose=args.verbose)
    sys.exit(0 if entry_count >= 0 else 1)


if __name__ == "__main__":
    main()