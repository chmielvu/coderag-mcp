#!/usr/bin/env python3
"""Suggest topics for a given domain/subdomain combination."""

import argparse
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from coderag_mcp.taxonomy import _TAXONOMY, get_suggested_topics


def fuzzy_match_domain(query: str) -> list[str]:
    """Find domains that fuzzy match the query."""
    query_normalized = query.lower().replace("-", "").replace("_", "")
    return [
        entry.domain
        for entry in _TAXONOMY
        if query_normalized in entry.domain.lower().replace("-", "").replace("_", "")
    ]


def fuzzy_match_subdomain(domain: str, query: str) -> list[str]:
    """Find subdomains for a domain that fuzzy match the query."""
    query_normalized = query.lower().replace("-", "").replace("_", "")
    return [
        entry.subdomain
        for entry in _TAXONOMY
        if entry.domain == domain and query_normalized in entry.subdomain.lower().replace("-", "").replace("_", "")
    ]


def suggest_for_domain(domain: str):
    """Suggest subdomains and their topics for a domain."""
    normalized_domain = domain.lower().replace("-", "").replace("_", "")
    matching_entries = [
        entry
        for entry in _TAXONOMY
        if entry.domain.lower().replace("-", "").replace("_", "") == normalized_domain
    ]

    if not matching_entries:
        # Try fuzzy matching
        fuzzy_matches = fuzzy_match_domain(domain)
        if fuzzy_matches:
            print(f"Domain '{domain}' not found. Did you mean:")
            for match in sorted(set(fuzzy_matches)):
                print(f"  - {match}")
        else:
            print(f"No matching domain found for: {domain}")
            print("\nAvailable domains:")
            for d in sorted(set(entry.domain for entry in _TAXONOMY)):
                print(f"  - {d}")
        return 1

    print(f"Suggestions for '{matching_entries[0].domain}':")
    print("=" * 60)
    for entry in sorted(matching_entries, key=lambda e: e.subdomain):
        print(f"\n{entry.subdomain}:")
        for topic in sorted(entry.topics):
            print(f"  - {topic}")

    return 0


def suggest_for_subdomain(domain: str, subdomain: str):
    """Suggest topics for a specific domain/subdomain pair."""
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
        # Try fuzzy matching for domain first
        fuzzy_domains = fuzzy_match_domain(domain)
        if fuzzy_domains:
            print(f"Domain '{domain}' not found. Did you mean:")
            for match in sorted(set(fuzzy_domains)):
                print(f"  - {match}")
            return 1

        # Then try fuzzy matching for subdomain
        if fuzzy_domains:
            # Use the first fuzzy match for domain
            fuzzy_subdomains = fuzzy_match_subdomain(fuzzy_domains[0], subdomain)
            if fuzzy_subdomains:
                print(f"Subdomain '{subdomain}' not found in '{fuzzy_domains[0]}'. Did you mean:")
                for match in sorted(set(fuzzy_subdomains)):
                    print(f"  - {match}")
                return 1

        print(f"No matching domain/subdomain found for: {domain}/{subdomain}")
        return 1

    print(f"Suggested topics for '{matching.domain}/{matching.subdomain}':")
    print("=" * 60)
    for topic in sorted(matching.topics):
        print(f"  - {topic}")

    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Suggest topics for a domain/subdomain combination"
    )
    parser.add_argument(
        "domain",
        help="Domain (e.g., 'web-development', 'testing', 'languages')"
    )
    parser.add_argument(
        "subdomain",
        nargs="?",
        help="Subdomain (e.g., 'frontend', 'unit-testing', 'typescript'). "
             "If omitted, suggests all subdomains for the domain."
    )
    parser.add_argument(
        "--fuzzy",
        action="store_true",
        help="Enable fuzzy matching for domain/subdomain names"
    )

    args = parser.parse_args()

    if args.subdomain:
        return suggest_for_subdomain(args.domain, args.subdomain)
    else:
        return suggest_for_domain(args.domain)


if __name__ == "__main__":
    sys.exit(main())