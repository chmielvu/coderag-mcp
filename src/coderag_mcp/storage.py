"""Session storage backend factory for FastMCP.

Provides RocksDB, Disk, and Memory store options for session state persistence.
"""
from __future__ import annotations

import logging
from pathlib import Path

from .config import SETTINGS

logger = logging.getLogger(__name__)


def build_session_store():
    """Build appropriate session state store based on configuration.

    Returns:
        - RocksDBStore for 'rocksdb' type (persistent, high-performance)
        - DiskStore for 'disk' type (persistent, file-backed)
        - MemoryStore for 'memory' type (in-memory, lost on restart)
    """
    store_type = SETTINGS.session_store_type

    if store_type == "rocksdb":
        try:
            from key_value.aio.stores.rocksdb import RocksDBStore

            db_path = Path(SETTINGS.session_store_path)
            db_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"Using RocksDB session store at {db_path}")
            return RocksDBStore(path=str(db_path))
        except ImportError as e:
            logger.warning(f"RocksDB not available ({e}), falling back to disk store")
            store_type = "disk"

    if store_type == "disk":
        from key_value.aio.stores.disk import DiskStore

        cache_path = Path(SETTINGS.session_store_path)
        cache_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"Using Disk session store at {cache_path}")
        return DiskStore(directory=str(cache_path))

    # Default: in-memory store
    from key_value.aio.stores.memory import MemoryStore

    logger.info("Using in-memory session store (no persistence)")
    return MemoryStore()