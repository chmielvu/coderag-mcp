from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import yaml
from pydantic import BaseModel, Field, model_validator

from .models import LoadedSource, SourceRecord
from .taxonomy import validate_taxonomy
from .utils import stable_id


def load_sources_from_spec(source: SourceSpec, timeout_seconds: float) -> list[LoadedSource]:
    """Load a single source from a SourceSpec (used by job processing)."""
    metadata = SourceRecord(
        source_ref=source.url or source.path or "",
        vendor=source.vendor.strip(),
        framework=source.framework.strip().lower(),
        language=source.language.strip().lower(),
        domain=source.domain,
        subdomain=source.subdomain,
        topics=source.topics,
        source_kind=source.source_kind,
        title=source.title,
    )
    domain, subdomain, topics = validate_taxonomy(metadata.domain, metadata.subdomain, metadata.topics)
    metadata.domain = domain
    metadata.subdomain = subdomain
    metadata.topics = topics
    text = _read_text(metadata.source_ref, timeout_seconds)
    return [
        LoadedSource(
            metadata=metadata,
            source_url=_canonical_source_url(metadata.source_ref),
            content=text,
            content_type=_infer_content_type(metadata.source_ref),
            source_hash=stable_id(metadata.source_ref),
            content_hash=stable_id(text),
        )
    ]


class SourceSpec(BaseModel):
    path: str | None = None
    url: str | None = None
    vendor: str
    framework: str
    language: str
    domain: str
    subdomain: str
    topics: list[str] = Field(default_factory=list)
    source_kind: str
    title: str | None = None

    @model_validator(mode="after")
    def validate_location(self) -> "SourceSpec":
        if bool(self.path) == bool(self.url):
            raise ValueError("Exactly one of 'path' or 'url' must be provided")
        return self


class CatalogManifest(BaseModel):
    sources: list[SourceSpec]


def load_manifest(path_or_url: str, timeout_seconds: float) -> CatalogManifest:
    content = _read_text(path_or_url, timeout_seconds)
    payload: dict[str, Any]
    if path_or_url.endswith(".json"):
        payload = json.loads(content)
    else:
        payload = yaml.safe_load(content)
    return CatalogManifest.model_validate(payload)


def load_sources(path_or_url: str, timeout_seconds: float) -> list[LoadedSource]:
    manifest = load_manifest(path_or_url, timeout_seconds)
    loaded: list[LoadedSource] = []
    for source in manifest.sources:
        metadata = SourceRecord(
            source_ref=source.path or source.url or "",
            vendor=source.vendor.strip(),
            framework=source.framework.strip().lower(),
            language=source.language.strip().lower(),
            domain=source.domain,
            subdomain=source.subdomain,
            topics=source.topics,
            source_kind=source.source_kind,
            title=source.title,
        )
        domain, subdomain, topics = validate_taxonomy(metadata.domain, metadata.subdomain, metadata.topics)
        metadata.domain = domain
        metadata.subdomain = subdomain
        metadata.topics = topics
        text = _read_text(metadata.source_ref, timeout_seconds)
        loaded.append(
            LoadedSource(
                metadata=metadata,
                source_url=_canonical_source_url(metadata.source_ref),
                content=text,
                content_type=_infer_content_type(metadata.source_ref),
                source_hash=stable_id(metadata.source_ref),
                content_hash=stable_id(text),
            )
        )
    return loaded


def _read_text(path_or_url: str, timeout_seconds: float) -> str:
    if path_or_url.startswith(("http://", "https://")):
        with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
            response = client.get(_to_raw_github_url(path_or_url))
            response.raise_for_status()
            return response.text
    return Path(path_or_url).read_text(encoding="utf-8")


def _canonical_source_url(path_or_url: str) -> str:
    return _to_raw_github_url(path_or_url) if path_or_url.startswith(("http://", "https://")) else str(Path(path_or_url).resolve())


def _to_raw_github_url(url: str) -> str:
    if url.startswith("https://raw.githubusercontent.com/"):
        return url
    if url.startswith("https://github.com/") and "/blob/" in url:
        return url.replace("https://github.com/", "https://raw.githubusercontent.com/").replace("/blob/", "/")
    return url


def _infer_content_type(source_ref: str) -> str:
    suffix = Path(source_ref.split("?")[0]).suffix.lower()
    if suffix == ".ipynb":
        return "notebook"
    if suffix in {".md", ".mdx"}:
        return "markdown"
    return "code"
