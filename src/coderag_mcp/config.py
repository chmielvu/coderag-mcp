from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(slots=True)
class Settings:
    server_name: str = os.getenv("CODERAG_SERVER_NAME", "coderag-mcp")
    db_path: str = os.getenv("CODERAG_DB_PATH", ".coderag_db")

    documents_table: str = os.getenv("CODERAG_DOCUMENTS_TABLE", "documents")
    chunks_table: str = os.getenv("CODERAG_CHUNKS_TABLE", "chunks")
    concepts_table: str = os.getenv("CODERAG_CONCEPTS_TABLE", "concepts")
    relations_table: str = os.getenv("CODERAG_RELATIONS_TABLE", "relations")
    jobs_table: str = os.getenv("CODERAG_JOBS_TABLE", "jobs")

    # Embedding dimension: 1024 for voyage-code-3 (default)
    embed_dim: int = int(os.getenv("CODERAG_EMBED_DIM", "1024"))
    hybrid_limit: int = int(os.getenv("CODERAG_HYBRID_LIMIT", "30"))
    code_limit: int = int(os.getenv("CODERAG_CODE_LIMIT", "15"))
    relation_limit: int = int(os.getenv("CODERAG_RELATION_LIMIT", "10"))
    rerank_limit: int = int(os.getenv("CODERAG_RERANK_LIMIT", "40"))
    top_k: int = int(os.getenv("CODERAG_TOP_K", "3"))

    request_timeout_seconds: float = float(os.getenv("CODERAG_REQUEST_TIMEOUT", "30"))
    fetch_timeout_seconds: float = float(os.getenv("CODERAG_FETCH_TIMEOUT", "20"))

    # LanceDB timeout settings for Windows/local filesystem operations
    db_operation_timeout_seconds: float = float(os.getenv("CODERAG_DB_TIMEOUT", "60"))
    index_wait_timeout_seconds: float = float(os.getenv("CODERAG_INDEX_TIMEOUT", "120"))

    # Voyage AI settings (embedder)
    voyage_api_key: str = os.getenv("CODERAG_VOYAGE_API_KEY", "")
    embedder_name: str = os.getenv("CODERAG_EMBEDDER", "voyage")
    embedder_model: str = os.getenv("CODERAG_EMBEDDER_MODEL", "voyage-code-3")

    # Cloudflare AI settings (reranker only)
    cloudflare_account_id: str = os.getenv("CODERAG_CLOUDFLARE_ACCOUNT_ID", "")
    cloudflare_api_token: str = os.getenv("CODERAG_CLOUDFLARE_API_TOKEN", "")
    reranker_name: str = os.getenv("CODERAG_RERANKER", "cloudflare")
    reranker_model: str = os.getenv(
        "CODERAG_RERANKER_MODEL", "@cf/baai/bge-reranker-base"
    )

    # Chunking settings (LangChain)
    chunk_size: int = int(os.getenv("CODERAG_CHUNK_SIZE", "512"))
    chunk_overlap: int = int(os.getenv("CODERAG_CHUNK_OVERLAP", "50"))

    default_eval_path: str = os.getenv(
        "CODERAG_EVAL_DATASET",
        "evals/retrieval_gold.sample.json",
    )

    # Session storage settings (RocksDB/DiskStore)
    session_store_type: str = os.getenv("CODERAG_SESSION_STORE_TYPE", "memory")
    session_store_path: str = os.getenv(
        "CODERAG_SESSION_STORE_PATH", ".coderag_session_db"
    )
    session_store_max_size: int = int(
        os.getenv("CODERAG_SESSION_STORE_MAX_SIZE", str(100 * 1024 * 1024))
    )  # 100MB

    # Observability settings (query logs and metrics)
    observability_store_type: str = os.getenv(
        "CODERAG_OBSERVABILITY_STORE_TYPE", "disk"
    )
    observability_path: str = os.getenv(
        "CODERAG_OBSERVABILITY_PATH", ".coderag_observability"
    )

    # Agentic RAG settings (LangGraph + Ollama Cloud)
    ollama_api_key: str = os.getenv("OLLAMA_API_KEY", "")
    agent_model: str = os.getenv("CODERAG_AGENT_MODEL", "deepseek-v4-flash")
    agent_max_refinements: int = int(os.getenv("CODERAG_AGENT_MAX_REFINEMENTS", "5"))
    agent_timeout_seconds: float = float(os.getenv("CODERAG_AGENT_TIMEOUT", "120"))


SETTINGS = Settings()
