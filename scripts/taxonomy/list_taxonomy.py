#!/usr/bin/env python3
"""List available taxonomy domains and subdomains."""

import argparse
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from coderag_mcp.taxonomy import _TAXONOMY, get_suggested_topics


def format_taxonomy_entry(entry, show_topics: bool = False, show_count: bool = False):
    """Format a taxonomy entry for display."""
    result = f"  - {entry.subdomain}"
    if show_count:
        result += f" ({len(entry.topics)} topics)"
    if show_topics:
        result += f"\n    Topics: {', '.join(entry.topics)}"
    return result


def list_domains():
    """List all domains with their subdomains."""
    domains = {}
    for entry in _TAXONOMY:
        if entry.domain not in domains:
            domains[entry.domain] = []
        domains[entry.domain].append(entry)

    print("Available Taxonomy Domains")
    print("=" * 50)
    for domain in sorted(domains.keys()):
        print(f"\n{domain}:")
        for entry in sorted(domains[domain], key=lambda e: e.subdomain):
            print(format_taxonomy_entry(entry, show_count=True))


def list_subdomains(domain: str):
    """List subdomains for a specific domain."""
    normalized_domain = domain.lower().replace("-", "").replace("_", "")
    matching_entries = [
        entry
        for entry in _TAXONOMY
        if entry.domain.lower().replace("-", "").replace("_", "") == normalized_domain
    ]

    if not matching_entries:
        print(f"No matching domain found for: {domain}")
        print("\nAvailable domains:")
        for d in sorted(set(entry.domain for entry in _TAXONOMY)):
            print(f"  - {d}")
        return 1

    print(f"Subdomains for '{matching_entries[0].domain}':")
    print("=" * 50)
    for entry in sorted(matching_entries, key=lambda e: e.subdomain):
        print(format_taxonomy_entry(entry, show_topics=True))

    return 0


def list_topics(domain: str, subdomain: str):
    """List topics for a specific domain/subdomain pair."""
    normalized_domain = domain.lower().replace("-", "").replace("_", "")
    normalized_subdomain = subdomain.lower().replace("-", "").replace("_", "")

    matching = next(
        (
            entry
            for entry in _TAXONOMY
            if (
                entry.domain.lower().replace("-", "").replace("_", "") == normalized_domain
                and entry.subdomain.lower().replace("-", "").replace("_", "") == normalized_subdomain
            )
        ),
        None,
    )

    if not matching:
        print(f"No matching domain/subdomain found for: {domain}/{subdomain}")
        return 1

    print(f"Topics for '{matching.domain}/{matching.subdomain}':")
    print("=" * 50)
    for topic in sorted(matching.topics):
        print(f"  - {topic}")

    return 0


def suggest_topics(domain: str, subdomain: str):
    """Get suggested topics for a domain/subdomain pair."""
    topics = get_suggested_topics(domain, subdomain)

    if topics is None:
        print(f"No suggested topics found for: {domain}/{subdomain}")
        return 1

    print(f"Suggested topics for '{domain}/{subdomain}':")
    print("=" * 50)
    for topic in sorted(topics):
        print(f"  - {topic}")

    return 0


def main():
    parser = argparse.ArgumentParser(
        description="List available taxonomy domains, subdomains, and topics"
    )
    parser.add_argument(
        "domain",
        nargs="?",
        help="Domain to list (e.g., 'web-development', 'testing')"
    )
    parser.add_argument(
        "subdomain",
        nargs="?",
        help="Subdomain to list (e.g., 'frontend', 'unit-testing')"
    )
    parser.add_argument(
        "--suggest",
        action="store_true",
        help="Show suggested topics for domain/subdomain"
    )

    args = parser.parse_args()

    if args.suggest:
        if not args.domain or not args.subdomain:
            parser.error("--suggest requires both domain and subdomain")
        return suggest_topics(args.domain, args.subdomain)

    if args.domain and args.subdomain:
        return list_topics(args.domain, args.subdomain)
    elif args.domain:
        return list_subdomains(args.domain)
    else:
        list_domains()
        return 0


if __name__ == "__main__":
    sys.exit(main())