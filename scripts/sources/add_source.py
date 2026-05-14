#!/usr/bin/env python3
"""
Interactive source addition with validation and catalog regeneration.

This script adds a new source to an existing collection manifest with
taxonomy validation and automatic catalog regeneration.

Usage:
    python scripts/sources/add_source.py --collection NAME [options]

Options:
    --collection NAME    Collection name (required)
    --name NAME          Source identifier (required)
    --url URL            Remote source URL
    --path PATH          Local filesystem path
    --domain DOMAIN      Top-level taxonomy domain (required)
    --subdomain SUBDOMAIN Second-level taxonomy subdomain (required)
    --topics TOPICS      Comma-separated topics (required)
    --description DESC   Source description
    --trust-tier TIER    Trust tier (official, credible, community, experimental)
    --source-kind KIND   Source kind (repo, docs, notebook, cookbook, tutorial)
    --dry-run            Show changes without applying
    --verbose            Enable verbose output
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import yaml

# Add project src to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from coderag_mcp.taxonomy import validate_taxonomy
from coderag_mcp.utils import slugify

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Constants
MANIFESTS_DIR = project_root / "manifests"
COLLECTIONS_DIR = MANIFESTS_DIR / "collections"
CATALOG_GENERATOR = project_root / "scripts" / "catalog" / "generate_catalog.py"

# Valid enum values
VALID_SOURCE_KINDS = {"repo", "docs", "notebook", "cookbook", "tutorial"}
VALID_TRUST_TIERS = {"official", "credible", "community", "experimental"}


def detect_source_kind(url_or_path: str) -> str:
    """Auto-detect source kind from URL or path."""
    url_or_path_lower = url_or_path.lower()

    if ".ipynb" in url_or_path_lower:
        return "notebook"
    elif "github.com" in url_or_path_lower or "gitlab.com" in url_or_path_lower:
        return "repo"
    elif "docs" in url_or_path_lower or "readthedocs.io" in url_or_path_lower:
        return "docs"
    elif "cookbook" in url_or_path_lower or "examples" in url_or_path_lower:
        return "cookbook"
    else:
        return "tutorial"


def load_collection(collection_name: str) -> dict:
    """Load a collection manifest by name."""
    collection_path = COLLECTIONS_DIR / f"{collection_name}.yaml"

    if not collection_path.exists():
        raise ValueError(f"Collection '{collection_name}' not found at {collection_path}")

    with open(collection_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def check_duplicate_name(collection: dict, source_name: str) -> bool:
    """Check if a source name already exists in the collection."""
    if "spec" not in collection or "sources" not in collection["spec"]:
        return False

    existing_names = [s.get("name") for s in collection["spec"]["sources"]]
    return source_name in existing_names


def validate_source_name(source_name: str) -> bool:
    """Validate that source name is in kebab-case."""
    normalized = slugify(source_name)
    return source_name == normalized and len(source_name) > 0


def build_source_entry(
    name: str,
    url: str | None,
    path: str | None,
    domain: str,
    subdomain: str,
    topics: list[str],
    description: str | None,
    source_kind: str,
    trust_tier: str,
) -> dict:
    """Build a source entry dictionary."""
    source = {
        "name": name,
        "domain": domain,
        "subdomain": subdomain,
        "topics": topics,
        "source_kind": source_kind,
        "trust_tier": trust_tier,
    }

    if url:
        source["url"] = url
    if path:
        source["path"] = path
    if description:
        source["description"] = description

    return source


def add_source(
    collection_name: str,
    name: str,
    url: str | None,
    path: str | None,
    domain: str,
    subdomain: str,
    topics: list[str],
    description: str | None,
    trust_tier: str,
    source_kind: str | None,
    dry_run: bool = False,
    verbose: bool = False,
) -> None:
    """Add a new source to a collection manifest."""

    # Load collection
    logger.info(f"Loading collection: {collection_name}")
    collection = load_collection(collection_name)

    # Check for duplicate names
    if check_duplicate_name(collection, name):
        raise ValueError(f"Source '{name}' already exists in collection '{collection_name}'")

    # Validate source name
    if not validate_source_name(name):
        raise ValueError(
            f"Invalid source name '{name}': must be kebab-case (lowercase with hyphens only)"
        )

    # Validate one of url or path is provided
    if not url and not path:
        raise ValueError("One of --url or --path must be specified")

    # Validate taxonomy
    logger.info(f"Validating taxonomy: {domain}/{subdomain} with topics: {topics}")
    try:
        validate_taxonomy(domain, subdomain, topics)
    except ValueError as e:
        raise ValueError(f"Taxonomy validation failed: {e}")

    # Auto-detect source kind if not specified
    if not source_kind:
        url_or_path = url or path
        if url_or_path:
            source_kind = detect_source_kind(url_or_path)
        else:
            source_kind = "repo"
        logger.info(f"Auto-detected source kind: {source_kind}")

    # Validate source_kind
    if source_kind not in VALID_SOURCE_KINDS:
        raise ValueError(
            f"Invalid source_kind '{source_kind}': must be one of {VALID_SOURCE_KINDS}"
        )

    # Validate trust_tier
    if trust_tier not in VALID_TRUST_TIERS:
        raise ValueError(
            f"Invalid trust_tier '{trust_tier}': must be one of {VALID_TRUST_TIERS}"
        )

    # Build source entry
    source = build_source_entry(
        name=name,
        url=url,
        path=path,
        domain=domain,
        subdomain=subdomain,
        topics=topics,
        description=description,
        source_kind=source_kind,
        trust_tier=trust_tier,
    )

    if verbose:
        logger.info(f"Source entry:")
        logger.info(yaml.dump(source, default_flow_style=False, indent=2))

    # Add source to collection
    if not dry_run:
        if "spec" not in collection:
            collection["spec"] = {}
        if "sources" not in collection["spec"]:
            collection["spec"]["sources"] = []

        collection["spec"]["sources"].append(source)

        # Save collection
        collection_path = COLLECTIONS_DIR / f"{collection_name}.yaml"
        with open(collection_path, "w", encoding="utf-8") as f:
            yaml.dump(collection, f, default_flow_style=False, sort_keys=False)

        logger.info(f"Added source '{name}' to collection '{collection_name}'")

    # Regenerate catalog
    logger.info("Regenerating catalog...")
    import subprocess

    result = subprocess.run(
        [sys.executable, str(CATALOG_GENERATOR)],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        logger.warning(f"Catalog regeneration failed: {result.stderr}")
    elif verbose:
        logger.info(result.stdout)

    if not dry_run:
        logger.info("Done!")
    else:
        logger.info("Dry run - no changes made")


def list_collections() -> None:
    """List all available collections."""
    collection_files = list(COLLECTIONS_DIR.glob("*.yaml"))

    if not collection_files:
        logger.info("No collection manifests found")
        return

    logger.info("Available collections:")
    for collection_file in sorted(collection_files):
        logger.info(f"  - {collection_file.stem}")


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Add a new source to a collection manifest",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Add a GitHub notebook
  python scripts/sources/add_source.py \\
    --collection lancedb \\
    --name hybrid-search \\
    --url https://raw.githubusercontent.com/lancedb/vectordb-recipes/main/examples/Hybrid.ipynb \\
    --domain retrieval \\
    --subdomain vector-databases \\
    --topics "hybrid-search, bm25"

  # Add a local notebook
  python scripts/sources/add_source.py \\
    --collection huggingface \\
    --name my-example \\
    --path C:/path/to/example.ipynb \\
    --domain models \\
    --subdomain llms \\
    --topics "inference, provider-apis" \\
    --description "My custom example"
        """,
    )

    parser.add_argument("--collection", "-c", help="Collection name (required)")
    parser.add_argument("--name", "-n", help="Source identifier (required)")
    parser.add_argument("--url", help="Remote source URL")
    parser.add_argument("--path", help="Local filesystem path")
    parser.add_argument("--domain", "-d", help="Top-level taxonomy domain (required)")
    parser.add_argument("--subdomain", "-s", help="Second-level taxonomy subdomain (required)")
    parser.add_argument("--topics", "-t", help="Comma-separated topics (required)")
    parser.add_argument("--description", help="Source description")
    parser.add_argument(
        "--trust-tier",
        choices=list(VALID_TRUST_TIERS),
        default="credible",
        help="Trust tier (default: credible)",
    )
    parser.add_argument(
        "--source-kind",
        choices=list(VALID_SOURCE_KINDS),
        help="Source kind (auto-detected if not specified)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show changes without applying")
    parser.add_argument("--list", "-l", action="store_true", help="List available collections")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose output")

    args = parser.parse_args()

    if args.list:
        list_collections()
        return

    if not args.collection:
        parser.error("--collection is required (use --list to see available collections)")
    if not args.name:
        parser.error("--name is required")
    if not args.domain:
        parser.error("--domain is required")
    if not args.subdomain:
        parser.error("--subdomain is required")
    if not args.topics:
        parser.error("--topics is required")

    if args.verbose:
        logger.setLevel(logging.DEBUG)

    topics = [t.strip() for t in args.topics.split(",") if t.strip()]

    try:
        add_source(
            collection_name=args.collection,
            name=args.name,
            url=args.url,
            path=args.path,
            domain=args.domain,
            subdomain=args.subdomain,
            topics=topics,
            description=args.description,
            trust_tier=args.trust_tier,
            source_kind=args.source_kind,
            dry_run=args.dry_run,
            verbose=args.verbose,
        )
        sys.exit(0)
    except Exception as e:
        logger.error(f"Error: {e}")
        if args.verbose:
            import traceback

            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()