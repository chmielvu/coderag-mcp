from __future__ import annotations

import hashlib
import re
from typing import Iterable

from .models import SearchFilters

_WORD_RE = re.compile(r"[A-Za-z0-9_./:-]+")


def slugify(value: str) -> str:
    lowered = value.strip().lower().replace("_", "-").replace(" ", "-")
    return re.sub(r"[^a-z0-9-]+", "", lowered)


def stable_id(*parts: str) -> str:
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()
    return digest[:16]


def quote_sql(value: str) -> str:
    return value.replace("'", "''")


def build_scalar_filter(filters: SearchFilters) -> str | None:
    clauses: list[str] = []
    for field_name in ("domain", "subdomain", "framework", "language", "vendor", "source_kind"):
        value = getattr(filters, field_name)
        if value:
            clauses.append(f"{field_name} = '{quote_sql(value)}'")
    return " AND ".join(clauses) if clauses else None


def apply_topic_filter(rows: list[dict], topics: list[str]) -> list[dict]:
    if not topics:
        return rows
    required = {slugify(topic) for topic in topics}
    return [row for row in rows if required.intersection({slugify(topic) for topic in row.get("topics", [])})]


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in _WORD_RE.findall(text)]


def short_excerpt(text: str, limit: int = 280) -> str:
    collapsed = " ".join(text.split())
    return collapsed if len(collapsed) <= limit else f"{collapsed[: limit - 3].rstrip()}..."


def chunked(items: Iterable[str], size: int) -> list[list[str]]:
    batch: list[str] = []
    output: list[list[str]] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            output.append(batch)
            batch = []
    if batch:
        output.append(batch)
    return output
