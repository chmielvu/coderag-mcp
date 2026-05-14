from __future__ import annotations

from .store import LanceCatalogStore

LOGICAL_TABLES = ("documents", "chunks", "concepts", "relations")


class CatalogInspector:
    def __init__(self, store: LanceCatalogStore) -> None:
        self.store = store

    def schema_summary(self, table_name: str | None = None) -> dict[str, object]:
        tables = [table_name] if table_name else list(LOGICAL_TABLES)
        return {
            "db_path": self.store.settings.db_path,
            "tables": [self._table_summary(name) for name in tables],
        }

    def inspect_table(self, table_name: str, limit: int) -> dict[str, object]:
        table = self.store.table(table_name)
        return {
            "table": table_name,
            "row_count": table.count_rows(),
            "rows": table.search().limit(limit).to_list(),
        }

    def inspect_relations(self, target_id: str, limit: int) -> dict[str, object]:
        rows = self.store.get_relations_for_targets([target_id])
        rows.sort(key=lambda row: (row["relation_type"], row["from_id"], row["to_id"]))
        return {
            "target_id": target_id,
            "relation_count": len(rows),
            "relations": rows[:limit],
        }

    def _table_summary(self, table_name: str) -> dict[str, object]:
        physical_name = getattr(self.store.settings, f"{table_name}_table")
        table = self.store.table(table_name)
        return {
            "table": table_name,
            "physical_name": physical_name,
            "row_count": table.count_rows(),
            "columns": [
                {
                    "name": field.name,
                    "type": str(field.type),
                }
                for field in table.schema
            ],
            "indexes": [
                {
                    "name": index.name,
                    "type": str(index.index_type),
                    "columns": list(index.columns),
                }
                for index in table.list_indices()
            ],
        }
