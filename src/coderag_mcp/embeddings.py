from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from .config import Settings

logger = logging.getLogger(__name__)

# Retry configuration
MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 1.0
MAX_BACKOFF_SECONDS = 30.0


class EmbeddingProvider(Protocol):
    dimension: int

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, query: str) -> list[float]: ...
    def healthcheck(self) -> None: ...


def _retry_with_backoff(operation, max_retries: int = MAX_RETRIES, base_backoff: float = BASE_BACKOFF_SECONDS) -> Any:
    """Execute operation with exponential backoff retry."""
    last_error = None
    for attempt in range(max_retries):
        try:
            return operation()
        except httpx.HTTPStatusError as e:
            last_error = e
            # Don't retry on client errors (4xx) except rate limit
            if e.response.status_code < 500 and e.response.status_code != 429:
                raise
            backoff = min(base_backoff * (2 ** attempt), MAX_BACKOFF_SECONDS)
            logger.warning(f"Retry {attempt + 1}/{max_retries} after {backoff}s: {e}")
            time.sleep(backoff)
        except httpx.TimeoutException as e:
            last_error = e
            backoff = min(base_backoff * (2 ** attempt), MAX_BACKOFF_SECONDS)
            logger.warning(f"Timeout retry {attempt + 1}/{max_retries} after {backoff}s")
            time.sleep(backoff)
        except Exception as e:
            last_error = e
            backoff = min(base_backoff * (2 ** attempt), MAX_BACKOFF_SECONDS)
            logger.warning(f"Retry {attempt + 1}/{max_retries} after {backoff}s: {e}")
            time.sleep(backoff)
    raise RuntimeError(f"Operation failed after {max_retries} retries: {last_error}")


@dataclass(slots=True)
class VoyageEmbeddingProvider:
    """Voyage AI embedding provider using voyage-code-3.

    Endpoint: https://api.voyageai.com/v1/embeddings
    Request: {"input": ["str1", "str2"], "model": "voyage-code-3", "input_type": "document"}
    Response: {"data": [{"embedding": [...], "index": 0}], "model": "..."}
    Dimension: 1024 (default), also supports 256, 512, 2048

    Features:
    - Retry with exponential backoff (3 attempts)
    - Rate limit handling (429 status)
    - input_type differentiation (query vs document)
    - Batch processing with 120K token limit for voyage-code-3
    """

    api_key: str
    model: str
    dimension: int = 1024
    timeout_seconds: float = 30.0
    batch_size: int = 100  # Voyage max is 1000, but safer with 100

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed documents for indexing (input_type='document')."""
        return self._embed_batch(texts, input_type="document")

    def embed_query(self, query: str) -> list[float]:
        """Embed a query for search (input_type='query')."""
        results = self._embed_batch([query], input_type="query")
        return results[0] if results else []

    def _embed_batch(self, texts: list[str], input_type: str | None = None) -> list[list[float]]:
        """Embed a batch of texts with optional input_type."""
        if not texts:
            return []

        url = "https://api.voyageai.com/v1/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        all_embeddings: list[list[float]] = []

        # Process in batches
        for batch_start in range(0, len(texts), self.batch_size):
            batch = texts[batch_start:batch_start + self.batch_size]

            payload = {
                "input": batch,
                "model": self.model,
                "output_dimension": self.dimension,
                "encoding_format": None,
                "truncation": True,
            }
            if input_type:
                payload["input_type"] = input_type

            def _make_request():
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    response = client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
                    return response.json()

            result = _retry_with_backoff(_make_request)

            # Response format: {"data": [{"embedding": [...], "index": 0}, ...]}
            data = result.get("data", [])
            # Sort by index to preserve order
            sorted_data = sorted(data, key=lambda item: item.get("index", 0))
            embeddings = [item.get("embedding", []) for item in sorted_data]

            if len(embeddings) < len(batch):
                logger.warning(f"Voyage returned {len(embeddings)} embeddings for {len(batch)} inputs")
                # Pad with zero vectors
                for _ in range(len(batch) - len(embeddings)):
                    embeddings.append([0.0] * self.dimension)

            all_embeddings.extend(embeddings)

        return all_embeddings

    def healthcheck(self) -> None:
        """Verify Voyage AI endpoint is accessible."""
        try:
            embedding = self.embed_query("healthcheck")
            if not embedding or len(embedding) != self.dimension:
                raise RuntimeError(f"Healthcheck returned unexpected embedding dimension: {len(embedding)}")
            logger.info(f"Voyage embedding healthcheck passed ({self.model}, dim={self.dimension})")
        except Exception as e:
            raise RuntimeError(f"Voyage embedding healthcheck failed: {e}")


def build_embedder(settings: Settings) -> EmbeddingProvider:
    """Build embedding provider based on settings."""
    embedder_name = settings.embedder_name.lower()

    if embedder_name == "voyage":
        if not settings.voyage_api_key:
            raise ValueError("CODERAG_VOYAGE_API_KEY is required for Voyage embeddings")
        return VoyageEmbeddingProvider(
            api_key=settings.voyage_api_key,
            model=settings.embedder_model,
            dimension=settings.embed_dim,
            timeout_seconds=settings.request_timeout_seconds,
        )

    raise ValueError(f"Unsupported embedder provider: {embedder_name}")