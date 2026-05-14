from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import pyarrow as pa

from .config import Settings
from .models import CatalogStats, JobRecord, SearchFilters
from .taxonomy import seed_concepts
from .utils import apply_topic_filter, build_scalar_filter, quote_sql

logger = logging.getLogger(__name__)


class TimeoutError(Exception):
    """Custom timeout error for database operations."""
    pass


class LanceCatalogStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._db = None
        self._tables: dict[str, Any] = {}
        self._initialized = False

    @property
    def db(self):
        if self._db is None:
            import lancedb

            self._db = lancedb.connect(self.settings.db_path)
        return self._db

    def reset(self) -> None:
        for table_name in self._table_names():
            try:
                self.db.drop_table(table_name)
            except Exception:
                pass  # Table may not exist
        self._tables.clear()
        self._initialized = False
        self._ensure_tables()
        self.upsert_concepts(seed_concepts())

    def ensure_runtime_ready(self) -> None:
        self._ensure_tables()
        self._require_indexes("documents")
        self._require_indexes("chunks")
        self._require_indexes("concepts")
        self._require_indexes("relations")

    def upsert_documents(self, rows: list[dict[str, object]]) -> None:
        self._upsert("documents", "document_id", rows)
        if rows:
            # Create indexes after data exists (deferred from _ensure_tables)
            table = self.table("documents")
            try:
                self._create_scalar_indexes("documents", table)
                self._create_fts_index("documents", table)
            except Exception as e:
                logger.warning(f"Index creation deferred due to: {e}")

    def upsert_chunks(self, rows: list[dict[str, object]]) -> None:
        self._upsert("chunks", "chunk_id", rows)
        if rows:
            # Create indexes after data exists (deferred from _ensure_tables)
            table = self.table("chunks")
            try:
                self._create_scalar_indexes("chunks", table)
                self._create_fts_index("chunks", table)
                self._create_vector_indexes()
            except Exception as e:
                # Index creation may fail on concurrent operations, log and continue
                logger.warning(f"Index creation deferred due to: {e}")

    def upsert_concepts(self, rows: list[dict[str, object]]) -> None:
        self._upsert("concepts", "concept_id", rows)

    def replace_relations(self, rows: list[dict[str, object]]) -> None:
        table = self.table("relations")
        table.add(rows, mode="overwrite")
        self._create_scalar_indexes("relations", table)

    def table(self, logical_name: str):
        self._ensure_tables()
        table_name = getattr(self.settings, f"{logical_name}_table")
        if table_name not in self._tables:
            self._tables[table_name] = self.db.open_table(table_name)
        return self._tables[table_name]

    def search_hybrid(self, query: str, vector: list[float], filters: SearchFilters, limit: int) -> list[dict]:
        builder = (
            self.table("chunks")
            .search(query_type="hybrid", vector_column_name="dense_vector", fts_columns="lexical_text")
            .text(query)
            .vector(vector)
        )
        expr = build_scalar_filter(filters)
        if expr:
            builder = builder.where(expr)
        rows = builder.limit(limit).to_list()
        return apply_topic_filter(rows, filters.topics)

    def search_code(self, vector: list[float], filters: SearchFilters, limit: int) -> list[dict]:
        builder = self.table("chunks").search(vector, vector_column_name="code_vector").metric("cosine")
        expr = build_scalar_filter(filters)
        if expr:
            builder = builder.where(expr)
        rows = builder.limit(limit).to_list()
        return apply_topic_filter(rows, filters.topics)

    def search_concepts(self, query: str, limit: int = 8) -> list[dict]:
        return self.table("concepts").search(query, query_type="fts", fts_columns="search_text").limit(limit).to_list()

    def get_chunk(self, chunk_id: str) -> dict | None:
        rows = self.table("chunks").search().where(f"chunk_id = '{quote_sql(chunk_id)}'").limit(1).to_list()
        return rows[0] if rows else None

    def get_document(self, document_id: str) -> dict | None:
        rows = self.table("documents").search().where(f"document_id = '{quote_sql(document_id)}'").limit(1).to_list()
        return rows[0] if rows else None

    def get_document_chunks(self, document_id: str) -> list[dict]:
        rows = self.table("chunks").search().where(f"document_id = '{quote_sql(document_id)}'").limit(256).to_list()
        return sorted(rows, key=lambda row: row["ordinal"])

    def get_chunks_by_ids(self, chunk_ids: list[str]) -> list[dict]:
        if not chunk_ids:
            return []
        expr = " OR ".join(f"chunk_id = '{quote_sql(chunk_id)}'" for chunk_id in chunk_ids)
        rows = self.table("chunks").search().where(expr).limit(len(chunk_ids)).to_list()
        order = {chunk_id: index for index, chunk_id in enumerate(chunk_ids)}
        return sorted(rows, key=lambda row: order[row["chunk_id"]])

    def get_relations_for_targets(self, target_ids: list[str]) -> list[dict]:
        if not target_ids:
            return []
        expr = " OR ".join(f"from_id = '{quote_sql(target_id)}' OR to_id = '{quote_sql(target_id)}'" for target_id in target_ids)
        return self.table("relations").search().where(expr).limit(512).to_list()

    def get_document_relations(self, document_id: str) -> list[dict]:
        expr = f"from_id = '{quote_sql(document_id)}' OR to_id = '{quote_sql(document_id)}'"
        return self.table("relations").search().where(expr).limit(512).to_list()

    def all_documents(self) -> list[dict]:
        return self.table("documents").search().limit(100000).to_list()

    def all_chunks(self) -> list[dict]:
        return self.table("chunks").search().limit(100000).to_list()

    def stats(self) -> CatalogStats:
        return CatalogStats(
            documents=self.table("documents").count_rows(),
            chunks=self.table("chunks").count_rows(),
            concepts=self.table("concepts").count_rows(),
            relations=self.table("relations").count_rows(),
        )

    # Job management methods
    def upsert_job(self, job: JobRecord) -> None:
        """Create or update a job record."""
        self._upsert("jobs", "job_id", [job.model_dump()])

    def get_job(self, job_id: str) -> JobRecord | None:
        """Get a job by ID."""
        rows = self.table("jobs").search().where(f"job_id = '{quote_sql(job_id)}'").limit(1).to_list()
        if not rows:
            return None
        return JobRecord.model_validate(rows[0])

    def list_jobs(self, status: str | None = None, limit: int = 50) -> list[JobRecord]:
        """List jobs, optionally filtered by status."""
        table = self.table("jobs")
        if status:
            rows = table.search().where(f"status = '{quote_sql(status)}'").limit(limit).to_list()
        else:
            rows = table.search().limit(limit).to_list()
        return [JobRecord.model_validate(row) for row in rows]

    def update_job_progress(self, job_id: str, items_processed: int, progress: float) -> None:
        """Update job progress."""
        job = self.get_job(job_id)
        if job is None:
            return
        job.items_processed = items_processed
        job.progress = progress
        job.updated_at = _now_utc()
        self.upsert_job(job)

    def update_job_status(self, job_id: str, status: str, error_message: str | None = None) -> None:
        """Update job status."""
        job = self.get_job(job_id)
        if job is None:
            return
        job.status = status
        if error_message:
            job.error_message = error_message
        job.updated_at = _now_utc()
        self.upsert_job(job)

    def cancel_job(self, job_id: str) -> bool:
        """Cancel a job if it's pending or running."""
        job = self.get_job(job_id)
        if job is None:
            return False
        if job.status in ("pending", "running"):
            job.status = "cancelled"
            job.updated_at = _now_utc()
            self.upsert_job(job)
            return True
        return False

    def _ensure_tables(self) -> None:
        if self._initialized:
            return
        for logical_name, schema in self._schemas().items():
            table_name = getattr(self.settings, f"{logical_name}_table")
            try:
                table = self.db.open_table(table_name)
            except Exception:
                table = self.db.create_table(table_name, pa.Table.from_pylist([], schema=schema))
            self._tables[table_name] = table
            # Only create scalar indexes on existing tables with data
            # FTS/vector indexes will be created after data is inserted
            try:
                row_count = table.count_rows()
                if row_count > 0:
                    self._create_scalar_indexes(logical_name, table)
            except Exception:
                pass  # Table might be newly created without data
        self._initialized = True

    def _upsert(self, logical_name: str, key: str, rows: list[dict[str, object]]) -> None:
        if not rows:
            return
        self.table(logical_name).merge_insert(key).when_matched_update_all().when_not_matched_insert_all().execute(rows)

    def _create_fts_index(self, logical_name: str, table) -> None:
        # Note: wait_timeout is not supported by create_fts_index in current LanceDB version
        # It may be supported in future versions or for remote tables
        if logical_name == "documents":
            self._run_index_op(lambda: table.create_fts_index("catalog_text", replace=True))
        elif logical_name == "chunks":
            self._run_index_op(
                lambda: table.create_fts_index(
                    "lexical_text",
                    replace=True,
                    with_position=True,
                    lower_case=True,
                    stem=False,
                    remove_stop_words=False,
                    max_token_length=80,
                )
            )
        else:
            self._run_index_op(lambda: table.create_fts_index("search_text", replace=True))

    def _create_scalar_indexes(self, logical_name: str, table) -> None:
        scalar_columns = {
            "documents": ("vendor", "framework", "language", "domain", "subdomain", "source_kind"),
            "chunks": ("document_id", "ordinal", "vendor", "framework", "language", "domain", "subdomain", "source_kind", "chunk_kind"),
            "concepts": ("kind", "parent_id"),
            "relations": ("from_id", "to_id", "relation_type"),
        }[logical_name]
        for column in scalar_columns:
            index_type = "BTREE" if column in {"document_id", "ordinal", "parent_id", "from_id", "to_id"} else "BITMAP"
            self._run_index_op(lambda column=column, index_type=index_type: table.create_scalar_index(column, index_type=index_type, replace=True))
        for label_column in {"documents": ("topics",), "chunks": ("topics", "symbols", "imports"), "concepts": ("aliases",), "relations": ()}[logical_name]:
            self._run_index_op(lambda label_column=label_column: table.create_scalar_index(label_column, index_type="LABEL_LIST", replace=True))

    def _create_vector_indexes(self) -> None:
        table = self.table("chunks")
        row_count = table.count_rows()
        index_type = "IVF_PQ" if row_count >= 256 else "IVF_FLAT"
        wait_timeout = timedelta(seconds=self.settings.index_wait_timeout_seconds)
        for vector_column in ("dense_vector", "code_vector"):
            # Try with wait_timeout first (may not be supported in all LanceDB versions)
            try:
                self._run_index_op(
                    lambda vector_column=vector_column, index_type=index_type, wait_timeout=wait_timeout: table.create_index(
                        vector_column_name=vector_column,
                        metric="cosine",
                        index_type=index_type,
                        replace=True,
                        wait_timeout=wait_timeout,
                    )
                )
            except TypeError:
                # Fallback without wait_timeout if not supported
                logger.debug(f"wait_timeout not supported for create_index, falling back")
                self._run_index_op(
                    lambda vector_column=vector_column, index_type=index_type: table.create_index(
                        vector_column_name=vector_column,
                        metric="cosine",
                        index_type=index_type,
                        replace=True,
                    )
                )

    def _require_indexes(self, logical_name: str) -> None:
        table = self.table(logical_name)
        if not table.list_indices():
            raise RuntimeError(f"Table '{logical_name}' has no indexes")

    @staticmethod
    def _run_index_op(operation, max_retries: int = 3) -> None:
        """Run an index operation with retry logic for transient failures."""
        for attempt in range(max_retries):
            try:
                operation()
                return
            except RuntimeError as exc:
                if _is_retryable_index_conflict(exc):
                    logger.debug(f"Index conflict on attempt {attempt + 1}, skipping")
                    return
                if attempt < max_retries - 1:
                    logger.warning(f"Index operation failed on attempt {attempt + 1}: {exc}, retrying...")
                    continue
                raise
            except Exception as exc:
                if attempt < max_retries - 1:
                    logger.warning(f"Index operation failed on attempt {attempt + 1}: {exc}, retrying...")
                    continue
                raise

    def _table_names(self) -> tuple[str, ...]:
        return (
            self.settings.documents_table,
            self.settings.chunks_table,
            self.settings.concepts_table,
            self.settings.relations_table,
            self.settings.jobs_table,
        )

    def _schemas(self) -> dict[str, pa.Schema]:
        vector = pa.list_(pa.float32(), self.settings.embed_dim)
        return {
            "documents": pa.schema(
                [
                    pa.field("document_id", pa.string()),
                    pa.field("source_url", pa.string()),
                    pa.field("vendor", pa.string()),
                    pa.field("framework", pa.string()),
                    pa.field("language", pa.string()),
                    pa.field("domain", pa.string()),
                    pa.field("subdomain", pa.string()),
                    pa.field("topics", pa.list_(pa.string())),
                    pa.field("source_kind", pa.string()),
                    pa.field("title", pa.string()),
                    pa.field("source_hash", pa.string()),
                    pa.field("content_hash", pa.string()),
                    pa.field("catalog_text", pa.string()),
                ]
            ),
            "chunks": pa.schema(
                [
                    pa.field("chunk_id", pa.string()),
                    pa.field("document_id", pa.string()),
                    pa.field("title", pa.string()),
                    pa.field("source_url", pa.string()),
                    pa.field("vendor", pa.string()),
                    pa.field("framework", pa.string()),
                    pa.field("language", pa.string()),
                    pa.field("domain", pa.string()),
                    pa.field("subdomain", pa.string()),
                    pa.field("topics", pa.list_(pa.string())),
                    pa.field("source_kind", pa.string()),
                    pa.field("ordinal", pa.int32()),
                    pa.field("chunk_kind", pa.string()),
                    pa.field("section_path", pa.string()),
                    pa.field("summary", pa.string()),
                    pa.field("content", pa.string()),
                    pa.field("lexical_text", pa.string()),
                    pa.field("symbols", pa.list_(pa.string())),
                    pa.field("imports", pa.list_(pa.string())),
                    pa.field("dense_vector", vector),
                    pa.field("code_vector", vector),
                    pa.field("token_count", pa.int32()),
                ]
            ),
            "concepts": pa.schema(
                [
                    pa.field("concept_id", pa.string()),
                    pa.field("kind", pa.string()),
                    pa.field("name", pa.string()),
                    pa.field("slug", pa.string()),
                    pa.field("parent_id", pa.string()),
                    pa.field("aliases", pa.list_(pa.string())),
                    pa.field("search_text", pa.string()),
                ]
            ),
            "relations": pa.schema(
                [
                    pa.field("relation_id", pa.string()),
                    pa.field("from_type", pa.string()),
                    pa.field("from_id", pa.string()),
                    pa.field("to_type", pa.string()),
                    pa.field("to_id", pa.string()),
                    pa.field("relation_type", pa.string()),
                    pa.field("weight", pa.float32()),
                    pa.field("evidence", pa.string()),
                ]
            ),
            "jobs": pa.schema(
                [
                    pa.field("job_id", pa.string()),
                    pa.field("job_type", pa.string()),
                    pa.field("status", pa.string()),
                    pa.field("progress", pa.float32()),
                    pa.field("items_total", pa.int32()),
                    pa.field("items_processed", pa.int32()),
                    pa.field("source_url", pa.string()),
                    pa.field("manifest_path", pa.string()),
                    pa.field("error_message", pa.string()),
                    pa.field("created_at", pa.string()),
                    pa.field("updated_at", pa.string()),
                ]
            ),
        }


def _is_retryable_index_conflict(error: RuntimeError) -> bool:
    message = str(error).lower()
    return "commit conflict" in message or "preempted by concurrent transaction" in message


def _now_utc() -> str:
    """Return current UTC timestamp as ISO string."""
    return datetime.now(timezone.utc).isoformat()
