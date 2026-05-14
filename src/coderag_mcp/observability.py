"""Observability module for query logging and metrics.

Provides RocksDB/DiskStore-backed storage for tracking query execution,
performance metrics, and SearchExplanation data.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import SETTINGS
from .models import SearchExplanation

logger = logging.getLogger(__name__)


class QueryLogStore:
    """Store for query logs and aggregated metrics."""

    def __init__(self) -> None:
        self._logs: list[dict[str, Any]] = []
        self._max_logs = 1000  # Keep last 1000 queries in memory
        self._initialized = False
        self._log_file: Path | None = None

    def setup(self) -> None:
        """Initialize the observability store and load existing logs."""
        obs_path = Path(SETTINGS.observability_path)
        obs_path.mkdir(parents=True, exist_ok=True)
        self._log_file = obs_path / "query_logs.json"
        self._initialized = True

        # Load existing logs from file for persistence
        if self._log_file.exists():
            try:
                with open(self._log_file) as f:
                    existing_logs = json.load(f)
                    if isinstance(existing_logs, list):
                        self._logs = existing_logs[-self._max_logs:]
                        logger.info(f"Loaded {len(self._logs)} existing query logs")
            except Exception as e:
                logger.warning(f"Failed to load existing logs: {e}")

        logger.info(f"Observability store initialized at {obs_path}")

    def log_query(
        self,
        tool_name: str,
        query: str,
        filters: dict[str, Any] | None,
        result_count: int,
        latency_ms: float,
        explanation: SearchExplanation | None = None,
        error: str | None = None,
    ) -> str:
        """Log a query execution with full metadata."""
        log_id = f"{datetime.now(timezone.utc).isoformat()}_{tool_name}"
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool_name": tool_name,
            "query": query,
            "filters": filters or {},
            "result_count": result_count,
            "latency_ms": round(latency_ms, 2),
            "error": error,
            # SearchExplanation data
            "intent": explanation.intent if explanation else "unknown",
            "concept_hits": explanation.concept_hits if explanation else [],
            "hybrid_candidates": explanation.hybrid_candidates if explanation else [],
            "code_candidates": explanation.code_candidates if explanation else [],
            "expanded_candidates": explanation.expanded_candidates if explanation else [],
            "reranked_candidates": explanation.reranked_candidates if explanation else [],
            "bonus_breakdown": explanation.bonus_breakdown if explanation else {},
        }
        self._logs.append(entry)
        # Trim to max size
        if len(self._logs) > self._max_logs:
            self._logs = self._logs[-self._max_logs:]
        # Auto-save every 10 queries
        if len(self._logs) % 10 == 0:
            self._save_to_file_async()
        return log_id

    def get_recent_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        """Retrieve recent query logs."""
        return self._logs[-limit:]

    def get_metrics_summary(self) -> dict[str, Any]:
        """Aggregate metrics from query logs."""
        if not self._logs:
            return {"total_queries": 0}

        total = len(self._logs)
        errors = sum(1 for log in self._logs if log.get("error"))
        avg_latency = sum(log.get("latency_ms", 0) for log in self._logs) / total
        max_latency = max(log.get("latency_ms", 0) for log in self._logs)
        min_latency = min(log.get("latency_ms", 0) for log in self._logs)

        tool_counts: dict[str, int] = {}
        intent_counts: dict[str, int] = {}
        for log in self._logs:
            tool_counts[log.get("tool_name", "unknown")] = tool_counts.get(log.get("tool_name", "unknown"), 0) + 1
            intent_counts[log.get("intent", "unknown")] = intent_counts.get(log.get("intent", "unknown"), 0) + 1

        return {
            "total_queries": total,
            "error_count": errors,
            "error_rate": round(errors / total, 4) if total > 0 else 0,
            "avg_latency_ms": round(avg_latency, 2),
            "max_latency_ms": round(max_latency, 2),
            "min_latency_ms": round(min_latency, 2),
            "tool_usage": tool_counts,
            "intent_distribution": intent_counts,
        }

    def save_to_file(self) -> None:
        """Persist logs to file (for durability)."""
        if not self._initialized or not self._log_file:
            return
        try:
            with open(self._log_file, "w") as f:
                json.dump(self._logs, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save observability logs: {e}")

    def _save_to_file_async(self) -> None:
        """Save logs to file (called automatically every 10 queries)."""
        self.save_to_file()


# Global observability store instance
_observability_store: QueryLogStore | None = None


def get_observability_store() -> QueryLogStore | None:
    """Get the global observability store."""
    return _observability_store


def setup_observability() -> QueryLogStore:
    """Initialize and return the observability store."""
    global _observability_store
    if _observability_store is None:
        _observability_store = QueryLogStore()
        _observability_store.setup()
    return _observability_store