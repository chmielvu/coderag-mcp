# FastMCP Backend Systems: Clarification & Docker-Free Options

**Key Finding:** FastMCP has **TWO DIFFERENT backend systems** with different purposes.

---

## 1. System Distinction

| System | Purpose | Library | Configured Via |
|--------|---------|---------|----------------|
| **Storage Backends** | Session state, caching, OAuth tokens, visibility data | `py-key-value-aio` | FastMCP constructor / env vars |
| **Docket Task Backends** | Background task queue execution | Docket | `FASTMCP_DOCKET_URL` env var |

**They are NOT the same thing.**

### Storage Backends (What you just found)

Used for:
- Session state persistence (`ctx.set_state()`, `ctx.get_state()`)
- Response caching (middleware caching)
- OAuth token storage
- Visibility rules

### Docket Task Backends (What we discussed earlier)

Used for:
- Background task execution with `task=True`
- Task progress tracking (`Progress`)
- Distributed worker coordination

---

## 2. Docker-Free Options Summary

### Storage Backends - Excellent Options!

| Backend | Server Required? | Persistence | Recommended For |
|---------|-----------------|-------------|-----------------|
| **MemoryStore** | ❌ No | ❌ Lost on restart | Development, testing |
| **FileTreeStore** | ❌ No | ✅ **Persists to files!** | **Single-server production** |
| **RocksDB** | ❌ No | ✅ **Embedded database!** | High-performance production |
| Redis | ✅ Yes | ✅ Yes | Multi-server deployments |

### Docket Task Backends - Limited Options

| Backend | Server Required? | Persistence | Recommended For |
|---------|-----------------|-------------|-----------------|
| **memory://** | ❌ No | ❌ Lost on restart | Development, short tasks |
| redis:// | ✅ Yes | ✅ Yes | Production, scaling |

---

## 3. Storage Backend Details (No Docker Required)

### 3.1 MemoryStore (Default)

```python
# Default - no configuration needed
from key_value.aio.stores.memory import MemoryStore

# Used automatically by FastMCP
mcp = FastMCP("my-server")  # MemoryStore is default
```

**Pros:** Zero setup, very fast
**Cons:** Data lost on restart

---

### 3.2 FileTreeStore (Recommended for Docker-Free Production!)

```python
from key_value.aio.stores.filetree import FileTreeStore
from key_value.aio.stores.filetree.strategies import (
    FileTreeV1KeySanitizationStrategy,
    FileTreeV1CollectionSanitizationStrategy,
)

file_store = FileTreeStore(
    path="./data/storage",
    key_strategy=FileTreeV1KeySanitizationStrategy(),
    collection_strategy=FileTreeV1CollectionSanitizationStrategy(),
)

mcp = FastMCP("my-server", cache_store=file_store)
```

**Features:**
- ✅ **Data persists across restarts**
- ✅ **No external dependencies**
- ✅ **Human-readable files** (can inspect/debug)
- ✅ **No Docker/Redis required**
- Recommended for "single-server production deployments"

**Installation:**
```bash
pip install py-key-value-aio[disk]
```

---

### 3.3 RocksDB (High-Performance Embedded Database)

```python
from key_value.aio.stores.rocksdb import RocksDBStore

rocks_store = RocksDBStore(path="./data/rocksdb")

mcp = FastMCP("my-server", cache_store=rocks_store)
```

**Features:**
- ✅ **Embedded high-performance key-value store**
- ✅ **No server required**
- ✅ **Production-grade persistence**
- ✅ **Optimized for fast read/write**
- Used by major databases (Qdrant uses RocksDB internally)

**Installation:**
```bash
pip install py-key-value-aio[rocksdb]
```

**Note:** RocksDB is listed as a "Local store" (stable for production use).

---

## 4. Configuration Patterns

### Environment Variable Approach

```bash
# Storage backend (not currently documented as env var pattern)
# Usually configured via Python code in FastMCP constructor

# Docket task backend
FASTMCP_DOCKET_URL=memory://  # In-memory tasks (default)
```

### Python Configuration

```python
from fastmcp import FastMCP
from key_value.aio.stores.rocksdb import RocksDBStore

# Configure storage backend
store = RocksDBStore(path="./data/fastmcp_state")

# Configure FastMCP
mcp = FastMCP(
    "coderag-mcp",
    instructions="...",
    cache_store=store,        # Storage backend for session/caching
    mask_error_details=True,
)

# Docket is separate - uses FASTMCP_DOCKET_URL env var
# memory:// by default (no Docker)
```

---

## 5. Practical Docker-Free Deployment

### Recommended Configuration for codeRAG MCP

```python
# server.py
from fastmcp import FastMCP
from key_value.aio.stores.rocksdb import RocksDBStore
from key_value.aio.stores.filetree import FileTreeStore

# Option A: RocksDB (high-performance)
storage = RocksDBStore(path="./data/storage")

# Option B: FileTree (human-readable, simpler)
# storage = FileTreeStore(path="./data/storage", ...)

mcp = FastMCP(
    SETTINGS.server_name,
    instructions=SERVER_INSTRUCTIONS,
    cache_store=storage,      # Persistent session state!
    mask_error_details=True,
)

# Background tasks use memory:// by default
# No Docker needed for either system!
```

### What This Achieves

| Feature | Backend | Docker Required? |
|---------|---------|------------------|
| Session state persistence | RocksDB/FileTreeStore | ❌ No |
| Caching persistence | RocksDB/FileTreeStore | ❌ No |
| OAuth token storage | RocksDB/FileTreeStore | ❌ No |
| Background task execution | memory:// | ❌ No |
| Task progress tracking | memory:// | ❌ No |

**Only trade-off:** Background tasks lost on restart (memory://).

---

## 6. When to Use Each Backend

### Storage Backend Decision Tree

```
Need persistent session state/caching?
│
├─ Development/Testing?
│   └─ MemoryStore (default) ✅
│
├─ Single-server production?
│   ├─ Need human-readable files for debugging?
│   │   └─ FileTreeStore ✅
│   └─ Need high performance?
│   │   └─ RocksDB ✅
│
├─ Multi-server deployment?
│   └─ Redis ✅ (requires Docker/server)
│
└─ Don't care about persistence?
    └─ MemoryStore (default) ✅
```

### Task Backend Decision Tree

```
Need background tasks?
│
├─ Development/Testing?
│   └─ memory:// (default) ✅
│
├─ Tasks must survive restarts?
│   └─ Redis required ⚠️ (Docker needed)
│
├─ Need horizontal scaling?
│   └─ Redis required ⚠️ (Docker needed)
│
└─ Short tasks (<60s), tolerate restart loss?
    └─ memory:// ✅ (no Docker)
```

---

## 7. Installation Summary

```bash
# Base FastMCP
pip install fastmcp

# Storage backend options (pick one)
pip install py-key-value-aio[disk]      # FileTreeStore
pip install py-key-value-aio[rocksdb]   # RocksDB

# Task backend - memory:// is built-in (fakeredis)
# No extra installation needed

# Only if you need Redis for tasks:
pip install py-key-value-aio[redis]     # Redis storage backend
# Plus: FASTMCP_DOCKET_URL=redis://...
```

---

## 8. Conclusion

**You CAN avoid Docker entirely with:**

1. **Storage Backend:** Use `RocksDBStore` or `FileTreeStore` for persistent session state, caching, OAuth tokens
2. **Task Backend:** Use `memory://` (default) for background tasks

**The only limitation:** Tasks lost on server restart. If that's unacceptable for ingestion operations, you'd need Redis for the task queue (but still use RocksDB/FileTree for storage).

**Recommended combo for codeRAG:**
```python
storage = RocksDBStore(path="./data/storage")
mcp = FastMCP("coderag-mcp", cache_store=storage)
# Tasks use memory:// by default
```

This gives:
- ✅ Persistent session state (users can resume workflows)
- ✅ Persistent caching (search results cached)
- ✅ No Docker/Redis required
- ⚠️ Tasks lost on restart (acceptable for most ingestion scenarios)

---

## References

- **Storage Backends:** https://gofastmcp.com/servers/storage-backends.md
- **py-key-value-aio:** https://github.com/strawgate/py-key-value
- **Task Backends:** https://gofastmcp.com/servers/tasks.md
- **RocksDict (RocksDB Python):** https://github.com/rocksdict/RocksDict