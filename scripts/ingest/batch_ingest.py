"""Batch ingest sources from a manifest."""
import sys
sys.path.insert(0, "src")

from coderag_mcp.config import SETTINGS
from coderag_mcp.service import CodeRAGService

def main():
    if len(sys.argv) < 2:
        print("Usage: python batch_ingest.py <manifest_path>")
        sys.exit(1)

    manifest_path = sys.argv[1]
    print(f"Ingesting from manifest: {manifest_path}")

    service = CodeRAGService(SETTINGS)

    print("Starting ingestion...")
    result = service.ingest_sources(manifest_path)

    print(f"Ingestion result: {result}")

    final = service.stats()
    print(f"\n=== Final Stats ===")
    print(f"Documents: {final.documents}")
    print(f"Chunks: {final.chunks}")
    print(f"Concepts: {final.concepts}")
    print(f"Relations: {final.relations}")

if __name__ == "__main__":
    main()