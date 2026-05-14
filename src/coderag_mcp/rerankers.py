from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from .config import Settings

logger = logging.getLogger(__name__)


class Reranker(Protocol):
    def score(self, query: str, documents: list[str]) -> list[float]: ...
    def healthcheck(self) -> None: ...


@dataclass(slots=True)
class CloudflareReranker:
    """Cloudflare AI reranker using bge-reranker-base.

    Endpoint: https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/@cf/baai/bge-reranker-base
    Request: {"query": "...", "contexts": [{"text": "..."}]}
    Response: {"result": {"response": [{"id": 0, "score": 0.95}, ...]}, "success": true, ...}
    """

    account_id: str
    api_token: str
    model: str
    timeout_seconds: float = 30.0

    def score(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []

        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model}"

        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

        # Cloudflare expects contexts as objects with "text" field
        contexts = [{"text": doc} for doc in documents]

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(
                    url,
                    headers=headers,
                    json={"query": query, "contexts": contexts},
                )
                response.raise_for_status()
                payload = response.json()

            if not payload.get("success", False):
                errors = payload.get("errors", [])
                raise RuntimeError(f"Cloudflare AI API error: {errors}")

            results = payload.get("result", {}).get("response", [])

            # Sort by id to preserve original order, extract scores
            ordered = sorted(results, key=lambda item: item.get("id", 0))
            scores = [float(item.get("score", 0.0)) for item in ordered]

            # If we didn't get all scores back, pad with zeros
            if len(scores) < len(documents):
                logger.warning(
                    f"Reranker returned {len(scores)} scores for {len(documents)} documents"
                )
                scores.extend([0.0] * (len(documents) - len(scores)))

            return scores

        except httpx.HTTPStatusError as e:
            logger.error(f"Cloudflare reranker HTTP error: {e}")
            raise RuntimeError(f"Reranker request failed: {e}")
        except Exception as e:
            logger.error(f"Cloudflare reranker error: {e}")
            raise

    def healthcheck(self) -> None:
        """Verify Cloudflare AI reranker endpoint is accessible."""
        try:
            scores = self.score("healthcheck", ["healthcheck"])
            if not scores:
                raise RuntimeError("Healthcheck returned empty scores")
            logger.info(f"Cloudflare reranker healthcheck passed ({self.model})")
        except Exception as e:
            raise RuntimeError(f"Cloudflare reranker healthcheck failed: {e}")


def build_reranker(settings: Settings) -> Reranker:
    if settings.reranker_name.lower() != "cloudflare":
        raise ValueError(f"Unsupported reranker provider: {settings.reranker_name}")

    if not settings.cloudflare_account_id:
        raise ValueError(
            "CODERAG_CLOUDFLARE_ACCOUNT_ID is required for Cloudflare reranker"
        )
    if not settings.cloudflare_api_token:
        raise ValueError(
            "CODERAG_CLOUDFLARE_API_TOKEN is required for Cloudflare reranker"
        )

    return CloudflareReranker(
        account_id=settings.cloudflare_account_id,
        api_token=settings.cloudflare_api_token,
        model=settings.reranker_model,
        timeout_seconds=settings.request_timeout_seconds,
    )
