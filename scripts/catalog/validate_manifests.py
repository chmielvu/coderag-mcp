#!/usr/bin/env python3
"""
Validate collection manifests against JSON schema and taxonomy rules.

This script validates all manifests/collections/*.yaml files and reports
any structural or content errors.

Usage:
    python scripts/catalog/validate_manifests.py [--collection NAME] [--verbose]
"""

from __future__ import annotations

import json
import logging
import sys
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
SCHEMA_PATH = MANIFESTS_DIR / "schemas" / "collection.schema.json"

# Valid enum values
VALID_DOMAINS = {
    "retrieval",
    "agent-systems",
    "models",
    "data",
    "web-development",
    "data-science",
    "testing",
    "devops",
    "languages",
    "security",
    "mobile",
    "api-design",
}

VALID_SOURCE_KINDS = {"repo", "docs", "notebook", "cookbook", "tutorial"}
VALID_TRUST_TIERS = {"official", "credible", "community", "experimental"}


def load_schema() -> dict:
    """Load the collection JSON schema for validation."""
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_collection(collection: dict, schema: dict) -> list[str]:
    """Validate a collection manifest against the JSON schema and rules."""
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
            if not name.replace("-", "").replace("_", "").isalnum() or name != name.lower():
                errors.append(f"Invalid metadata.name '{name}': must be kebab-case")
            if len(name) > 63:
                errors.append(f"metadata.name '{name}' exceeds maximum length of 63")

    # Validate spec
    if "spec" in collection:
        spec = collection["spec"]
        if "sources" not in spec:
            errors.append("Missing required field: spec.sources")
        else:
            sources = spec["sources"]
            if not isinstance(sources, list):
                errors.append("spec.sources must be an array")
            else:
                for i, source in enumerate(sources, 1):
                    source_errors = validate_source(source)
                    for error in source_errors:
                        errors.append(f"Source #{i} ({source.get('name', 'unknown')}): {error}")

        # Validate defaults if present
        if "defaults" in spec:
            defaults = spec["defaults"]
            defaults_errors = validate_defaults(defaults)
            for error in defaults_errors:
                errors.append(f"spec.defaults: {error}")

    return errors


def validate_defaults(defaults: dict) -> list[str]:
    """Validate the defaults section of a collection."""
    errors = []

    if "source_kind" in defaults and defaults["source_kind"] not in VALID_SOURCE_KINDS:
        errors.append(f"Invalid source_kind '{defaults['source_kind']}': must be one of {VALID_SOURCE_KINDS}")

    if "trust_tier" in defaults and defaults["trust_tier"] not in VALID_TRUST_TIERS:
        errors.append(f"Invalid trust_tier '{defaults['trust_tier']}': must be one of {VALID_TRUST_TIERS}")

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
        if not name.replace("-", "").replace("_", "").isalnum() or name != name.lower():
            errors.append(f"Invalid name '{name}': must be kebab-case")

    # Validate domain
    if "domain" in source and source["domain"] not in VALID_DOMAINS:
        errors.append(
            f"Invalid domain '{source['domain']}': must be one of {sorted(VALID_DOMAINS)}"
        )

    # Validate subdomain
    if "subdomain" in source:
        subdomain = source["subdomain"]
        if not subdomain.replace("-", "").replace("_", "").isalnum():
            errors.append(f"Invalid subdomain '{subdomain}': must be kebab-case")

    # Validate topics format
    if "topics" in source:
        topics = source["topics"]
        if not isinstance(topics, list) or len(topics) == 0:
            errors.append("topics must be a non-empty array")
        else:
            for topic in topics:
                if not topic.replace("-", "").replace("_", "").isalnum() or topic != topic.lower():
                    errors.append(f"Invalid topic '{topic}': must be kebab-case")

    # Validate source_kind
    if "source_kind" in source and source["source_kind"] not in VALID_SOURCE_KINDS:
        errors.append(
            f"Invalid source_kind '{source['source_kind']}': must be one of {VALID_SOURCE_KINDS}"
        )

    # Validate trust_tier
    if "trust_tier" in source and source["trust_tier"] not in VALID_TRUST_TIERS:
        errors.append(
            f"Invalid trust_tier '{source['trust_tier']}': must be one of {VALID_TRUST_TIERS}"
        )

    return errors


def validate_taxonomy_rules(source: dict) -> list[str]:
    """Validate taxonomy rules against the defined taxonomy."""
    errors = []

    domain = source.get("domain")
    subdomain = source.get("subdomain")
    topics = source.get("topics", [])

    if not domain or not subdomain:
        return errors  # Already caught by validate_source

    try:
        validate_taxonomy(domain, subdomain, topics)
    except ValueError as e:
        errors.append(str(e))

    return errors


def validate_manifest(collection_file: Path, verbose: bool = False) -> tuple[bool, list[str]]:
    """Validate a single collection manifest file."""
    collection_name = collection_file.stem

    try:
        with open(collection_file, "r", encoding="utf-8") as f:
            collection = yaml.safe_load(f)

        schema = load_schema()

        # Structural validation
        errors = validate_collection(collection, schema)

        # Taxonomy validation for each source
        if "spec" in collection and "sources" in collection["spec"]:
            for source in collection["spec"]["sources"]:
                taxonomy_errors = validate_taxonomy_rules(source)
                errors.extend(taxonomy_errors)

        is_valid = len(errors) == 0

        if verbose:
            logger.info(f"Validating {collection_name}: {'✓ PASS' if is_valid else '✗ FAIL'}")
            if errors:
                for error in errors:
                    logger.info(f"  - {error}")

        return is_valid, errors

    except Exception as e:
        error_msg = f"Failed to load/parse: {e}"
        if verbose:
            logger.error(f"  - {error_msg}")
        return False, [error_msg]


def validate_all(collection_name: str | None = None, verbose: bool = False) -> int:
    """Validate all or a specific collection manifest."""
    collection_files = []

    if collection_name:
        collection_file = COLLECTIONS_DIR / f"{collection_name}.yaml"
        if not collection_file.exists():
            logger.error(f"Collection manifest not found: {collection_file}")
            return 1
        collection_files.append(collection_file)
    else:
        collection_files = list(COLLECTIONS_DIR.glob("*.yaml"))
        if not collection_files:
            logger.warning(f"No collection manifests found in {COLLECTIONS_DIR}")
            return 0

    total_files = len(collection_files)
    valid_files = 0
    all_errors: list[tuple[str, list[str]]] = []

    for collection_file in collection_files:
        is_valid, errors = validate_manifest(collection_file, verbose)
        if is_valid:
            valid_files += 1
        else:
            all_errors.append((collection_file.stem, errors))

    # Summary
    logger.info(f"\nValidation Summary:")
    logger.info(f"  Total: {total_files}")
    logger.info(f"  Valid: {valid_files}")
    logger.info(f"  Invalid: {total_files - valid_files}")

    if all_errors:
        logger.info(f"\nErrors:")
        for name, errors in all_errors:
            logger.info(f"  {name}:")
            for error in errors:
                logger.info(f"    - {error}")

    return 0 if valid_files == total_files else 1


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Validate collection manifests")
    parser.add_argument("--collection", "-c", help="Validate specific collection by name")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose output")
    args = parser.parse_args()

    if args.verbose:
        logger.setLevel(logging.DEBUG)

    exit_code = validate_all(collection_name=args.collection, verbose=args.verbose)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()