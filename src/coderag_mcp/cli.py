from __future__ import annotations

import argparse
import json
from collections.abc import Callable

from .config import SETTINGS, Settings
from .service import CodeRAGService
from .server import run_server

ServiceFactory = Callable[[Settings], CodeRAGService]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coderag-mcp",
        description="CLI for the CodeRAG MCP server, catalog ingest, and database inspection.",
    )
    subparsers = parser.add_subparsers(dest="command")

    manifest_help = {"help": "Path or URL to a catalog manifest"}

    subparsers.add_parser("server", help="Run the MCP server")

    rebuild = subparsers.add_parser(
        "rebuild-catalog",
        aliases=["rebuild"],
        help="Drop all tables and rebuild the catalog from a manifest",
    )
    rebuild.add_argument("manifest", **manifest_help)

    ingest = subparsers.add_parser(
        "ingest-sources",
        aliases=["batch-ingest"],
        help="Batch ingest sources from a manifest and rebuild relations",
    )
    ingest.add_argument("manifest", **manifest_help)

    subparsers.add_parser("build-relations", help="Recompute relations from current documents and chunks")
    subparsers.add_parser("reset-db", help="Wipe database and reset all tables (use before rebuild-catalog)")
    subparsers.add_parser("stats", help="Show catalog table counts")

    schema = subparsers.add_parser("inspect-schema", help="Show schema, indexes, and row counts")
    schema.add_argument(
        "--table",
        choices=["documents", "chunks", "concepts", "relations"],
        help="Inspect one logical table only",
    )

    table = subparsers.add_parser("inspect-table", help="Show sample rows from a logical table")
    table.add_argument("table", choices=["documents", "chunks", "concepts", "relations"])
    table.add_argument("--limit", type=int, default=20, help="Maximum rows to show")

    chunk = subparsers.add_parser("inspect-chunk", help="Inspect a chunk payload")
    chunk.add_argument("chunk_id")
    chunk.add_argument("--include-document", action="store_true", help="Include parent document")
    chunk.add_argument("--include-neighbors", action="store_true", help="Include sibling chunk ids")
    chunk.add_argument("--include-relations", action="store_true", help="Include related chunk ids")

    document = subparsers.add_parser("inspect-document", help="Inspect a document payload")
    document.add_argument("document_id")
    document.add_argument("--include-chunks", action="store_true", help="Include chunk payloads")
    document.add_argument("--include-relations", action="store_true", help="Include linked concepts")

    relations = subparsers.add_parser("inspect-relations", help="Inspect relations touching a target id")
    relations.add_argument("target_id")
    relations.add_argument("--limit", type=int, default=50, help="Maximum relations to show")

    evaluate = subparsers.add_parser("run-eval", help="Run retrieval evaluation with Ragas ID metrics")
    evaluate.add_argument(
        "dataset",
        nargs="?",
        default=SETTINGS.default_eval_path,
        help="Path to an eval dataset JSON file",
    )

    search = subparsers.add_parser("search", help="Run search_examples from the CLI")
    search.add_argument("query")
    search.add_argument("--mode", choices=["compact", "full"], default="compact")
    search.add_argument("--limit", type=int, default=SETTINGS.top_k)
    _add_filter_args(search)

    explain = subparsers.add_parser("explain-search", help="Explain retrieval behavior for a query")
    explain.add_argument("query")
    explain.add_argument("--limit", type=int, default=SETTINGS.top_k)
    _add_filter_args(explain)

    # Job management commands
    list_jobs = subparsers.add_parser("list-jobs", help="List all indexing jobs")
    list_jobs.add_argument("--status", choices=["pending", "running", "completed", "failed", "cancelled"], help="Filter by status")

    get_job = subparsers.add_parser("get-job", help="Get job status by ID")
    get_job.add_argument("job_id")

    cancel_job = subparsers.add_parser("cancel-job", help="Cancel a pending or running job")
    cancel_job.add_argument("job_id")

    return parser


def main(argv: list[str] | None = None, service_factory: ServiceFactory = CodeRAGService) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return
    if args.command == "server":
        run_server()
        return

    service = service_factory(SETTINGS)
    payload = _dispatch(args, service)
    print(json.dumps(payload, indent=2))


def _dispatch(args: argparse.Namespace, service: CodeRAGService) -> dict | list[dict]:
    if args.command in {"rebuild-catalog", "rebuild"}:
        return service.rebuild_catalog(args.manifest).model_dump()
    if args.command in {"ingest-sources", "batch-ingest"}:
        return service.ingest_sources(args.manifest).model_dump()
    if args.command == "build-relations":
        return service.build_relations().model_dump()
    if args.command == "reset-db":
        service.store.reset()
        return {"status": "reset", "message": "Database wiped and reinitialized with seed concepts"}
    if args.command == "stats":
        return service.stats().model_dump()
    if args.command == "inspect-schema":
        return service.inspect_schema(args.table)
    if args.command == "inspect-table":
        return service.inspect_table(args.table, args.limit)
    if args.command == "inspect-chunk":
        return service.get_chunk(
            args.chunk_id,
            include_document=args.include_document,
            include_neighbors=args.include_neighbors,
            include_relations=args.include_relations,
        )
    if args.command == "inspect-document":
        return service.get_document(
            args.document_id,
            include_chunks=args.include_chunks,
            include_relations=args.include_relations,
        )
    if args.command == "inspect-relations":
        return service.inspect_relations(args.target_id, args.limit)
    if args.command == "run-eval":
        return service.run_eval(args.dataset).model_dump()
    if args.command == "search":
        results, _ = service.search_examples(
            args.query,
            filters=_build_filters(args),
            limit=args.limit,
            mode=args.mode,
            include_related=False,
        )
        return [result.model_dump() for result in results]
    if args.command == "explain-search":
        return service.explain_search(args.query, filters=_build_filters(args), limit=args.limit)
    if args.command == "list-jobs":
        jobs = service.store.list_jobs(status=args.status)
        return [job.model_dump() for job in jobs]
    if args.command == "get-job":
        job = service.store.get_job(args.job_id)
        return job.model_dump() if job else {"error": "Job not found"}
    if args.command == "cancel-job":
        cancelled = service.store.cancel_job(args.job_id)
        return {"job_id": args.job_id, "cancelled": cancelled}
    raise SystemExit(f"Unknown command: {args.command}")


def _add_filter_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--domain")
    parser.add_argument("--subdomain")
    parser.add_argument("--topic", dest="topics", action="append", default=[], help="Repeatable topic filter")
    parser.add_argument("--framework")
    parser.add_argument("--language")
    parser.add_argument("--vendor")
    parser.add_argument("--source-kind")


def _build_filters(args: argparse.Namespace):
    from .models import SearchFilters

    return SearchFilters(
        domain=getattr(args, "domain", None),
        subdomain=getattr(args, "subdomain", None),
        topics=getattr(args, "topics", []),
        framework=getattr(args, "framework", None),
        language=getattr(args, "language", None),
        vendor=getattr(args, "vendor", None),
        source_kind=getattr(args, "source_kind", None),
    )
