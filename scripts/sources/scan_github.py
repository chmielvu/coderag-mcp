#!/usr/bin/env python3
"""
Scan a GitHub repository for potential source files.

This script lists files in a GitHub repository matching a pattern
and outputs a YAML snippet for manual review and classification.

Usage:
    python scripts/sources/scan_github.py --repo OWNER/NAME [options]

Options:
    --repo OWNER/NAME    GitHub repository (required)
    --branch BRANCH      Branch name (default: main)
    --pattern PATTERN    File glob pattern (default: **/*.ipynb)
    --prefix PREFIX      URL prefix for raw files
    --output FILE        Write output to file instead of stdout
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from urllib.parse import urljoin

import requests
import yaml

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Constants
GITHUB_API_BASE = "https://api.github.com/repos"
GITHUB_RAW_BASE = "https://raw.githubusercontent.com"
DEFAULT_BRANCH = "main"
DEFAULT_PATTERN = "**/*.ipynb"


def get_repo_contents(
    owner: str, repo: str, branch: str = DEFAULT_BRANCH, path: str = ""
) -> list[dict]:
    """Get repository contents via GitHub API."""
    url = f"{GITHUB_API_BASE}/{owner}/{repo}/contents/{path}?ref={branch}"

    response = requests.get(url, timeout=30)
    response.raise_for_status()

    return response.json()


def scan_repository(
    owner: str,
    repo: str,
    branch: str = DEFAULT_BRANCH,
    pattern: str = DEFAULT_PATTERN,
) -> list[dict]:
    """Scan repository for files matching the pattern."""

    def traverse(current_path: str = "") -> list[dict]:
        """Recursively traverse repository."""
        files: list[dict] = []

        try:
            contents = get_repo_contents(owner, repo, branch, current_path)

            if not isinstance(contents, list):
                # Single file
                if "name" in contents and not contents["name"].startswith("."):
                    files.append(contents)
                return files

            for item in contents:
                if item["type"] == "file":
                    # Skip hidden files and common non-code files
                    name = item["name"]
                    if name.startswith(".") or name in [
                        "README.md",
                        "LICENSE",
                        "requirements.txt",
                        "setup.py",
                        "setup.cfg",
                        "pyproject.toml",
                        ".gitignore",
                    ]:
                        continue

                    # Apply pattern matching (simple glob for now)
                    if pattern == "**/*.ipynb":
                        if not name.endswith(".ipynb"):
                            continue
                    elif pattern == "**/*.py":
                        if not name.endswith(".py"):
                            continue
                    elif pattern == "**/*.ts" or pattern == "**/*.tsx":
                        if not (name.endswith(".ts") or name.endswith(".tsx")):
                            continue
                    elif pattern == "**/*.js" or pattern == "**/*.jsx":
                        if not (name.endswith(".js") or name.endswith(".jsx")):
                            continue

                    files.append(item)

                elif item["type"] == "dir":
                    # Recursively scan directory
                    files.extend(traverse(item["path"]))

        except requests.RequestException as e:
            logger.warning(f"Failed to scan {current_path}: {e}")

        return files

    return traverse()


def generate_raw_url(owner: str, repo: str, branch: str, path: str) -> str:
    """Generate raw GitHub URL for a file."""
    return f"{GITHUB_RAW_BASE}/{owner}/{repo}/{branch}/{path}"


def slugify_filename(filename: str) -> str:
    """Convert filename to kebab-case identifier."""
    # Remove extension
    name = Path(filename).stem

    # Replace common separators with hyphens
    for sep in ["_", " ", ".", "(", ")"]:
        name = name.replace(sep, "-")

    # Remove consecutive hyphens
    while "--" in name:
        name = name.replace("--", "-")

    # Lowercase and strip
    name = name.lower().strip("-")

    return name


def format_source_entry(file_info: dict, owner: str, repo: str, branch: str) -> str:
    """Format a source entry as YAML."""
    raw_url = generate_raw_url(owner, repo, branch, file_info["path"])
    name = slugify_filename(file_info["name"])

    entry = f"""- name: {name}
  url: {raw_url}
  domain: ???  # TODO: classify
  subdomain: ???
  topics: []
  # description: "{file_info['name']}"
"""
    return entry


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Scan GitHub repository for potential source files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Scan for Jupyter notebooks
  python scripts/sources/scan_github.py --repo lancedb/vectordb-recipes

  # Scan for Python files with custom pattern
  python scripts/sources/scan_github.py \\
    --repo huggingface/transformers \\
    --pattern "**/*.py" \\
    --branch main

  # Scan specific subdirectory
  python scripts/sources/scan_github.py \\
    --repo langchain-ai/langchain \\
    --pattern "**/*.ipynb" \\
    --output sources.yaml
        """,
    )

    parser.add_argument("--repo", required=True, help="GitHub repository in OWNER/NAME format")
    parser.add_argument("--branch", default=DEFAULT_BRANCH, help=f"Branch name (default: {DEFAULT_BRANCH})")
    parser.add_argument("--pattern", default=DEFAULT_PATTERN, help=f"File pattern (default: {DEFAULT_PATTERN})")
    parser.add_argument("--output", "-o", help="Write output to file")
    parser.add_argument("--limit", type=int, help="Limit number of results")

    args = parser.parse_args()

    # Parse repo
    try:
        owner, repo = args.repo.split("/", 1)
    except ValueError:
        parser.error("--repo must be in OWNER/NAME format")

    logger.info(f"Scanning {owner}/{repo} on branch '{args.branch}'...")
    logger.info(f"Pattern: {args.pattern}")

    # Scan repository
    files = scan_repository(owner, repo, args.branch, args.pattern)

    if not files:
        logger.info("No files found matching pattern")
        return

    # Apply limit
    if args.limit:
        files = files[:args.limit]

    logger.info(f"Found {len(files)} files")

    # Generate output
    output_lines = [
        f"# Potential sources from {owner}/{repo}",
        f"# Generated: {__import__('datetime').datetime.now().isoformat()}",
        f"# Pattern: {args.pattern}",
        f"# Total: {len(files)} files",
        f"#",
        f"# Copy this to your collection manifest and fill in:",
        f"#   - domain: Top-level taxonomy domain",
        f"#   - subdomain: Second-level taxonomy subdomain",
        f"#   - topics: Array of topic tags",
        f"#   - description: Optional description",
        "",
    ]

    for file_info in files:
        output_lines.append(format_source_entry(file_info, owner, repo, args.branch))

    output = "\n".join(output_lines)

    # Write output
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        logger.info(f"Output written to: {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()