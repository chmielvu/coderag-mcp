from __future__ import annotations

import json

from coderag_mcp import cli


class StubModel:
    def __init__(self, payload: dict):
        self.payload = payload

    def model_dump(self) -> dict:
        return self.payload


class StubService:
    def __init__(self, _settings):
        self.calls: list[tuple[str, object]] = []

    def inspect_schema(self, table_name=None):
        self.calls.append(("inspect_schema", table_name))
        return {"table": table_name}

    def stats(self):
        self.calls.append(("stats", None))
        return StubModel({"documents": 1, "chunks": 2, "concepts": 3, "relations": 4})

    def ingest_sources(self, manifest):
        self.calls.append(("ingest_sources", manifest))
        return StubModel({"manifest": manifest, "ok": True})


def test_main_without_command_prints_help(capsys):
    cli.main([], service_factory=StubService)
    output = capsys.readouterr().out
    assert "usage: coderag-mcp" in output
    assert "inspect-schema" in output


def test_help_flag_lists_admin_commands(capsys):
    parser = cli.build_parser()
    parser.print_help()
    output = capsys.readouterr().out
    assert "batch-ingest" in output
    assert "inspect-table" in output
    assert "explain-search" in output


def test_inspect_schema_command_uses_service(capsys):
    cli.main(["inspect-schema", "--table", "chunks"], service_factory=StubService)
    output = json.loads(capsys.readouterr().out)
    assert output == {"table": "chunks"}


def test_batch_ingest_alias_dispatches(capsys):
    cli.main(["batch-ingest", "manifest.json"], service_factory=StubService)
    output = json.loads(capsys.readouterr().out)
    assert output == {"manifest": "manifest.json", "ok": True}
