"""Middleware for query logging and performance tracking.

Provides ObservabilityMiddleware that captures tool execution metadata
and logs to QueryLogStore.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from fastmcp.server.middleware import Middleware, MiddlewareContext

from .observability import get_observability_store

logger = logging.getLogger(__name__)


class ObservabilityMiddleware(Middleware):
    """Middleware for query logging and performance tracking."""

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        """Log tool execution with latency and metadata."""
        start_time = time.perf_counter()
        tool_name = context.message.name
        arguments = dict(context.message.arguments) if context.message.arguments else {}
        query = arguments.get("query", arguments.get("chunk_id", arguments.get("document_id", "unknown")))
        filters = self._extract_filters(arguments)

        result_count = 0
        error: str | None = None

        try:
            result = await call_next(context)
            # Extract result count
            if isinstance(result, list):
                result_count = len(result)
            elif isinstance(result, dict) and result:
                result_count = 1
            return result
        except Exception as e:
            error = str(e)
            logger.error(f"Tool {tool_name} failed: {error}")
            raise
        finally:
            latency_ms = (time.perf_counter() - start_time) * 1000

            # Log to observability store
            obs_store = get_observability_store()
            if obs_store:
                try:
                    obs_store.log_query(
                        tool_name=tool_name,
                        query=str(query),
                        filters=filters,
                        result_count=result_count,
                        latency_ms=latency_ms,
                        explanation=None,  # Explanation not available in middleware context
                        error=error,
                    )
                except Exception as log_error:
                    logger.warning(f"Failed to log query: {log_error}")

    def _extract_filters(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Extract filter parameters from tool arguments."""
        filter_keys = (
            "domain",
            "subdomain",
            "topics",
            "framework",
            "language",
            "vendor",
            "source_kind",
        )
        return {k: v for k, v in arguments.items() if k in filter_keys and v is not None}