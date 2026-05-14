from __future__ import annotations

import asyncio
import logging
import traceback
import uuid
from typing import Any

from .config import SETTINGS
from .models import JobRecord, JobStatus, JobType, JobView
from .service import CodeRAGService
from .store import _now_utc

logger = logging.getLogger(__name__)


class JobManager:
    """Manages background indexing jobs with progress tracking and error isolation."""

    def __init__(self, service: CodeRAGService) -> None:
        self.service = service
        self._active_tasks: dict[str, asyncio.Task] = {}

    def create_job(
        self,
        job_type: str,
        source_url: str | None = None,
        manifest_path: str | None = None,
        items_total: int = 0,
    ) -> JobRecord:
        """Create a new job and store it."""
        job_id = uuid.uuid4().hex[:12]
        now = _now_utc()
        job = JobRecord(
            job_id=job_id,
            job_type=job_type,
            status=JobStatus.PENDING,
            progress=0.0,
            items_total=items_total,
            items_processed=0,
            source_url=source_url,
            manifest_path=manifest_path,
            error_message=None,
            created_at=now,
            updated_at=now,
        )
        self.service.store.upsert_job(job)
        logger.info(f"Created job {job_id} of type {job_type}")
        return job

    def get_job(self, job_id: str) -> JobView | None:
        """Get job with elapsed time calculation."""
        job = self.service.store.get_job(job_id)
        if job is None:
            return None
        return self._to_view(job)

    def list_jobs(self, status: str | None = None) -> list[JobView]:
        """List all jobs with elapsed time calculation."""
        jobs = self.service.store.list_jobs(status=status)
        return [self._to_view(job) for job in jobs]

    def cancel_job(self, job_id: str) -> bool:
        """Cancel a pending or running job."""
        if job_id in self._active_tasks:
            task = self._active_tasks[job_id]
            task.cancel()
            del self._active_tasks[job_id]
        return self.service.store.cancel_job(job_id)

    async def run_manifest_ingest(self, job_id: str, manifest_path: str, ctx: Any = None) -> None:
        """Run manifest ingestion with source-level error isolation."""
        job = self.service.store.get_job(job_id)
        if job is None:
            return

        errors: list[str] = []
        successful: int = 0

        try:
            self._update_status(job_id, JobStatus.RUNNING)
            if ctx:
                await ctx.info(f"Starting ingestion for job {job_id}")

            from .sources import load_manifest, load_sources_from_spec, LoadedSource

            manifest = load_manifest(manifest_path, SETTINGS.fetch_timeout_seconds)
            items_total = len(manifest.sources)
            self._update_total(job_id, items_total)

            all_loaded: list[LoadedSource] = []

            for i, source_spec in enumerate(manifest.sources):
                if self._check_cancelled(job_id):
                    if ctx:
                        await ctx.info(f"Job {job_id} cancelled")
                    return

                progress = (i + 1) / items_total if items_total > 0 else 1.0
                self._update_progress(job_id, i + 1, progress)
                if ctx:
                    await ctx.progress(progress, total=items_total, message=f"Loading source {i + 1}/{items_total}")

                # Source-level error isolation
                try:
                    loaded = load_sources_from_spec(source_spec, SETTINGS.fetch_timeout_seconds)
                    all_loaded.extend(loaded)
                    successful += 1
                except Exception as e:
                    source_ref = source_spec.url or source_spec.path or "unknown"
                    error_msg = f"Source {source_ref}: {str(e)[:100]}"
                    errors.append(error_msg)
                    logger.warning(f"Job {job_id} source error: {error_msg}")
                    if ctx:
                        await ctx.warning(f"Failed: {source_ref}")

            if ctx:
                await ctx.info(f"Processing embeddings for {len(all_loaded)} sources...")

            # Batch process with error handling
            try:
                result = self.service.catalog._upsert_loaded_sources(all_loaded)
                if ctx:
                    await ctx.info("Building relations...")
                self.service.build_relations()
            except Exception as e:
                errors.append(f"Embedding error: {str(e)[:200]}")
                logger.error(f"Job {job_id} embedding failed: {e}")

            # Determine final status based on results
            if successful == items_total:
                self._update_status(job_id, JobStatus.COMPLETED)
            elif successful > 0:
                # Partial success - mark completed but record errors
                self._update_status(job_id, JobStatus.COMPLETED)
                job = self.service.store.get_job(job_id)
                if job:
                    job.error_message = f"Partial success: {successful}/{items_total} sources. Errors: {errors[:3]}"
                    self.service.store.upsert_job(job)
            else:
                self._update_status(job_id, JobStatus.FAILED, f"All sources failed: {errors[:3]}")

            if ctx:
                await ctx.info(f"Job {job_id} done: {successful}/{items_total} succeeded")

        except asyncio.CancelledError:
            self._update_status(job_id, JobStatus.CANCELLED)
            logger.info(f"Job {job_id} was cancelled")
        except Exception as e:
            self._update_status(job_id, JobStatus.FAILED, str(e)[:500])
            logger.error(f"Job {job_id} failed: {e}\n{traceback.format_exc()}")
            if ctx:
                await ctx.error(f"Job failed: {e}")

    async def run_url_ingest(self, job_id: str, urls: list[str], metadata: dict, ctx: Any = None) -> None:
        """Run URL ingestion with URL-level error isolation."""
        job = self.service.store.get_job(job_id)
        if job is None:
            return

        errors: list[str] = []
        successful: int = 0

        try:
            self._update_status(job_id, JobStatus.RUNNING)
            items_total = len(urls)
            self._update_total(job_id, items_total)

            if ctx:
                await ctx.info(f"Starting URL ingestion for job {job_id} ({items_total} URLs)")

            from .sources import SourceSpec, load_sources_from_spec

            all_loaded: list[Any] = []

            for i, url in enumerate(urls):
                if self._check_cancelled(job_id):
                    if ctx:
                        await ctx.info(f"Job {job_id} cancelled")
                    return

                progress = (i + 1) / items_total if items_total > 0 else 1.0
                self._update_progress(job_id, i + 1, progress)
                if ctx:
                    await ctx.progress(progress, total=items_total, message=f"Ingesting {url}")

                source_spec = SourceSpec(
                    url=url,
                    vendor=metadata.get("vendor", "unknown"),
                    framework=metadata.get("framework", "unknown"),
                    language=metadata.get("language", "python"),
                    domain=metadata.get("domain", "general"),
                    subdomain=metadata.get("subdomain", "general"),
                    topics=metadata.get("topics", []),
                    source_kind=metadata.get("source_kind", "docs"),
                    title=metadata.get("title"),
                )

                # URL-level error isolation
                try:
                    loaded = load_sources_from_spec(source_spec, SETTINGS.fetch_timeout_seconds)
                    all_loaded.extend(loaded)
                    successful += 1
                except Exception as e:
                    error_msg = f"URL {url}: {str(e)[:100]}"
                    errors.append(error_msg)
                    logger.warning(f"Job {job_id} URL error: {error_msg}")
                    if ctx:
                        await ctx.warning(f"Failed: {url}")

            # Batch process
            try:
                result = self.service.catalog._upsert_loaded_sources(all_loaded)
                self.service.build_relations()
            except Exception as e:
                errors.append(f"Embedding error: {str(e)[:200]}")

            # Determine final status
            if successful == items_total:
                self._update_status(job_id, JobStatus.COMPLETED)
            elif successful > 0:
                self._update_status(job_id, JobStatus.COMPLETED)
                job = self.service.store.get_job(job_id)
                if job:
                    job.error_message = f"Partial: {successful}/{items_total} URLs. Errors: {errors[:3]}"
                    self.service.store.upsert_job(job)
            else:
                self._update_status(job_id, JobStatus.FAILED, f"All URLs failed: {errors[:3]}")

            if ctx:
                await ctx.info(f"Job {job_id} done: {successful}/{items_total} succeeded")

        except asyncio.CancelledError:
            self._update_status(job_id, JobStatus.CANCELLED)
        except Exception as e:
            self._update_status(job_id, JobStatus.FAILED, str(e)[:500])
            if ctx:
                await ctx.error(f"Job failed: {e}")

    def submit_job(self, job_type: str, manifest_path: str | None = None, urls: list[str] | None = None, metadata: dict | None = None) -> JobRecord:
        """Submit a job for background processing."""
        if job_type == JobType.MANIFEST_INGEST and manifest_path:
            job = self.create_job(job_type, manifest_path=manifest_path)
        elif job_type == JobType.URL_INGEST and urls:
            job = self.create_job(job_type, items_total=len(urls))
        else:
            raise ValueError(f"Invalid job configuration: type={job_type}")

        return job

    def _update_status(self, job_id: str, status: str, error_message: str | None = None) -> None:
        self.service.store.update_job_status(job_id, status, error_message)

    def _update_progress(self, job_id: str, items_processed: int, progress: float) -> None:
        self.service.store.update_job_progress(job_id, items_processed, progress)

    def _update_total(self, job_id: str, items_total: int) -> None:
        job = self.service.store.get_job(job_id)
        if job:
            job.items_total = items_total
            job.updated_at = _now_utc()
            self.service.store.upsert_job(job)

    def _check_cancelled(self, job_id: str) -> bool:
        job = self.service.store.get_job(job_id)
        return job is not None and job.status == JobStatus.CANCELLED

    def _to_view(self, job: JobRecord) -> JobView:
        """Convert JobRecord to JobView with elapsed time."""
        from datetime import datetime, timezone
        created = datetime.fromisoformat(job.created_at)
        elapsed = (datetime.now(timezone.utc) - created).total_seconds()
        return JobView(
            job_id=job.job_id,
            job_type=job.job_type,
            status=job.status,
            progress=job.progress,
            items_total=job.items_total,
            items_processed=job.items_processed,
            source_url=job.source_url,
            manifest_path=job.manifest_path,
            error_message=job.error_message,
            created_at=job.created_at,
            updated_at=job.updated_at,
            elapsed_seconds=elapsed,
        )