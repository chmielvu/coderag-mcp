#!/usr/bin/env python3
"""
Export local codebase as a collection manifest.

This script scans a local directory and generates a collection manifest
following the Backstage envelope pattern (apiVersion, kind, metadata, spec).

Usage:
    python scripts/catalog/export_local_manifest.py --path PATH --name NAME --domain DOMAIN --subdomain SUBDOMAIN [options]

Options:
    --path PATH         Directory to scan (required)
    --name NAME         Collection name (required)
    --domain DOMAIN     Taxonomy domain (required)
    --subdomain SUBDOMAIN Taxonomy subdomain (required)
    --topics TOPICS     Comma-separated topics (required)
    --vendor VENDOR     Vendor name (default: extracted from path)
    --framework FRAMEWORK Framework name (default: extracted from project)
    --language LANGUAGE Primary language (default: python)
    --output OUTPUT     Output file path (default: manifests/collections/{name}.yaml)
    --dry-run           Show manifest without writing
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, UTC
from pathlib import Path

import yaml

# Add project src to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from coderag_mcp.taxonomy import validate_taxonomy


# File extensions by language
LANGUAGE_EXTENSIONS = {
    "python": {".py", ".pyi"},
    "typescript": {".ts", ".tsx"},
    "javascript": {".js", ".jsx", ".mjs", ".cjs"},
    "rust": {".rs"},
    "go": {".go"},
    "java": {".java"},
    "markdown": {".md", ".mdx"},
    "notebook": {".ipynb"},
}


def detect_language(path: Path) -> str:
    """Detect primary language from file extensions."""
    extension_counts: dict[str, int] = {}

    for file_path in path.rglob("*"):
        if file_path.is_file():
            ext = file_path.suffix.lower()
            for lang, exts in LANGUAGE_EXTENSIONS.items():
                if ext in exts:
                    extension_counts[lang] = extension_counts.get(lang, 0) + 1

    if not extension_counts:
        return "python"

    return max(extension_counts, key=extension_counts.get)


def discover_source_files(
    path: Path,
    language: str,
    exclude_dirs: set[str] | None = None,
) -> list[Path]:
    """Discover source files matching the language."""
    if exclude_dirs is None:
        exclude_dirs = {
            "node_modules",
            ".git",
            "__pycache__",
            ".venv",
            "venv",
            "dist",
            "build",
            ".pytest_cache",
            ".mypy_cache",
            "test",
            "tests",  # optional - can include tests
        }

    extensions = LANGUAGE_EXTENSIONS.get(language, {".py"})
    files: list[Path] = []

    for ext in extensions:
        for file_path in path.rglob(f"*{ext}"):
            # Skip excluded directories
            if any(excluded in file_path.parts for excluded in exclude_dirs):
                continue
            files.append(file_path)

    return sorted(files)


def infer_source_kind(file_path: Path) -> str:
    """Infer source kind from file path."""
    name_lower = file_path.name.lower()

    if ".ipynb" in name_lower:
        return "notebook"
    if "example" in name_lower or "demo" in name_lower:
        return "cookbook"
    if "tutorial" in name_lower or "guide" in name_lower:
        return "tutorial"
    if "test" in file_path.parts:
        return "cookbook"  # test files as examples
    return "repo"


def slugify_name(file_path: Path) -> str:
    """Generate kebab-case name from file path."""
    # Remove extension and convert to kebab-case
    name = file_path.stem
    name = name.replace("_", "-").replace(".", "-")
    return name.lower()


def build_source_entry(
    file_path: Path,
    base_path: Path,
    domain: str,
    subdomain: str,
    topics: list[str],
    vendor: str,
    framework: str,
    language: str,
    trust_tier: str = "official",
) -> dict:
    """Build a source entry for a file."""
    relative_path = file_path.relative_to(base_path)
    name = slugify_name(relative_path.with_suffix(""))  # Use full relative path as name

    # Make name unique by including parent dir if needed
    if len(relative_path.parts) > 1:
        parent_slug = "-".join(p.replace("_", "-").lower() for p in relative_path.parts[:-1])
        name = f"{parent_slug}-{file_path.stem.replace('_', '-').lower()}"

    return {
        "name": name,
        "path": str(file_path),
        "domain": domain,
        "subdomain": subdomain,
        "topics": topics,
        "source_kind": infer_source_kind(file_path),
        "trust_tier": trust_tier,
        "vendor": vendor,
        "framework": framework,
        "language": language,
    }


def generate_collection_manifest(
    path: Path,
    name: str,
    domain: str,
    subdomain: str,
    topics: list[str],
    vendor: str,
    framework: str,
    language: str | None = None,
    trust_tier: str = "official",
    include_tests: bool = False,
) -> dict:
    """Generate a collection manifest for a local codebase."""
    # Auto-detect language if not specified
    if not language:
        language = detect_language(path)

    # Validate taxonomy
    try:
        validate_taxonomy(domain, subdomain, topics)
    except ValueError as e:
        print(f"Warning: Taxonomy validation: {e}")

    # Discover source files
    exclude_dirs = None if include_tests else {"test", "tests"}
    files = discover_source_files(path, language, exclude_dirs)

    if not files:
        print(f"Warning: No source files found for language '{language}' in {path}")
        return {}

    # Build source entries
    sources = [
        build_source_entry(
            file_path=f,
            base_path=path,
            domain=domain,
            subdomain=subdomain,
            topics=topics,
            vendor=vendor,
            framework=framework,
            language=language,
            trust_tier=trust_tier,
        )
        for f in files
    ]

    # Build manifest following Backstage envelope pattern
    manifest = {
        "apiVersion": "coderag.io/v1",
        "kind": "Collection",
        "metadata": {
            "name": name,
            "description": f"Source code collection for {name}",
            "createdAt": datetime.now(UTC).strftime("%Y-%m-%d"),
        },
        "spec": {
            "defaults": {
                "source_kind": "repo",
                "trust_tier": trust_tier,
                "vendor": vendor,
                "framework": framework,
                "language": language,
            },
            "sources": sources,
        },
    }

    return manifest


def main():
    parser = argparse.ArgumentParser(
        description="Export local codebase as a collection manifest",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--path", "-p", required=True, help="Directory to scan")
    parser.add_argument("--name", "-n", required=True, help="Collection name")
    parser.add_argument("--domain", "-d", required=True, help="Taxonomy domain")
    parser.add_argument("--subdomain", "-s", required=True, help="Taxonomy subdomain")
    parser.add_argument("--topics", "-t", required=True, help="Comma-separated topics")
    parser.add_argument("--vendor", default="", help="Vendor name")
    parser.add_argument("--framework", default="", help="Framework name")
    parser.add_argument("--language", default=None, help="Primary language (auto-detected if not specified)")
    parser.add_argument("--trust-tier", choices=["official", "credible", "community", "experimental"], default="official")
    parser.add_argument("--output", "-o", default=None, help="Output file path")
    parser.add_argument("--include-tests", action="store_true", help="Include test files")
    parser.add_argument("--dry-run", action="store_true", help="Show manifest without writing")

    args = parser.parse_args()

    path = Path(args.path).resolve()
    if not path.exists():
        print(f"Error: Path does not exist: {path}")
        sys.exit(1)

    topics = [t.strip() for t in args.topics.split(",") if t.strip()]

    # Infer vendor/framework from path if not provided
    if not args.vendor:
        args.vendor = path.name
    if not args.framework:
        args.framework = path.name

    # Generate manifest
    manifest = generate_collection_manifest(
        path=path,
        name=args.name,
        domain=args.domain,
        subdomain=args.subdomain,
        topics=topics,
        vendor=args.vendor,
        framework=args.framework,
        language=args.language,
        trust_tier=args.trust_tier,
        include_tests=args.include_tests,
    )

    if not manifest:
        print("Error: No sources found")
        sys.exit(1)

    # Output
    yaml_content = yaml.dump(manifest, default_flow_style=False, sort_keys=False, allow_unicode=True)

    if args.dry_run:
        print(yaml_content)
        print(f"\n{len(manifest['spec']['sources'])} sources discovered")
        return

    # Determine output path
    output_path = Path(args.output) if args.output else project_root / "manifests" / "collections" / f"{args.name}.yaml"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(yaml_content)

    print(f"Manifest written to: {output_path}")
    print(f"Sources: {len(manifest['spec']['sources'])}")


if __name__ == "__main__":
    main()