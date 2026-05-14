# FastMCP Background Tasks: Backend Alternatives Analysis

**Question:** Can Redis be replaced with an in-memory/in-process database that doesn't require running a server?

**Date:** 2026-04-22

---

## Answer Summary

**Yes, there is a built-in in-memory backend that requires zero server setup.**

FastMCP's Docket task queue supports two backend options:

| Backend | URL Format | Server Required? | Persistent? | Scalable? |
|---------|-----------|-----------------|-------------|-----------|
| **In-Memory** | `memory://` | ❌ No | ❌ No (tasks lost on restart) | ❌ Single-process only |
| **Redis** | `redis://host:port/db` | ✅ Yes | ✅ Yes | ✅ Multi-worker |

---

## 1. In-Memory Backend (`memory://`)

### What It Is

The `memory://` backend uses **fakeredis** - an in-memory Redis implementation that mimics Redis API without requiring a server. It's the **default** and requires zero configuration.

### How It Works

```python
# Docket internally uses fakeredis for memory:// URLs
# Source: src/fastmcp/server/tasks/context.py
# "For testing without Redis, use the in-memory backend"
# Uses FakeServer from fakeredis library
```

The implementation creates an in-memory Redis-compatible store:
- Same Redis API (lists, streams, pub/sub)
- No network I/O
- All data in Python process memory

### Configuration

```python
# Default - no configuration needed
# Just define your tools with task=True

@mcp.tool(task=True)
async def ingest_manifest(manifest_url: str, progress: Progress = Progress()):
    ...

# Or explicitly set (not needed since it's default):
# FASTMCP_DOCKET_URL=memory://
```

### Limitations

| Limitation | Impact | Mitigation |
|------------|--------|------------|
| **Tasks lost on restart** | In-progress tasks disappear | Use for short tasks (<60s) or tolerate restart loss |
| **~250ms pickup latency** | Slower than Redis (10ms) | Acceptable for development, may be slow for production |
| **Single-process only** | Can't add workers | All tasks run in main process; can't scale horizontally |
| **No persistence** | Can't resume after crash | Not suitable for critical long-running operations |

### When to Use

✅ **Recommended for:**
- Development and testing
- Single-server deployments
- Short-duration tasks (<60 seconds)
- When Redis setup overhead isn't worth it
- Prototyping background task functionality

❌ **Not recommended for:**
- Production with critical long-running tasks
- High-volume task processing
- Multi-worker deployments
- Tasks that must survive restarts

---

## 2. Redis Backend (`redis://`)

### What It Is

Production backend using Redis 5.0+ (with Streams support). Also supports Valkey (Redis fork).

### Advantages vs In-Memory

| Feature | Memory Backend | Redis Backend |
|---------|----------------|---------------|
| Task persistence | Lost on restart | ✅ Survives restarts |
| Pickup latency | ~250ms | ✅ Single-digit ms |
| Horizontal scaling | ❌ Single process | ✅ Multiple workers |
| Multi-process workers | ❌ Not supported | ✅ `fastmcp tasks worker` |

### Configuration

```bash
# Environment variable
export FASTMCP_DOCKET_URL="redis://localhost:6379/0"

# Or in .env file (note: double underscore for nested)
FASTMCP_DOCKET__URL=redis://localhost:6379/0
```

### Running Workers

```bash
# Scale horizontally
fastmcp tasks worker server.py --concurrency 4

# Multiple worker processes
fastmcp tasks worker server.py &
fastmcp tasks worker server.py &
```

---

## 3. Alternative: SQLite/File-Based (Not Available)

**Current Status:** FastMCP/Docket does NOT support SQLite or file-based backends.

The Docket library is specifically designed for Redis Streams (pub/sub messaging pattern), which SQLite doesn't support natively. The task queue requires:
- Pub/sub for task notifications
- Streams for ordered task storage
- Atomic operations for task locking

SQLite lacks these Redis-specific features.

### Why Not SQLite?

| Redis Feature | SQLite Equivalent | Status |
|--------------|-------------------|--------|
| Streams | Ordered queues | ❌ Not native |
| Pub/Sub | Triggers/listeners | ❌ No real pub/sub |
| Atomic LPUSH/RPOP | Transactions | ⚠️ Different semantics |
| TTL/Expiration | Manual cleanup | ❌ No auto-expiration |

**Workarounds exist (sqlite-queue libraries) but Docket doesn't support them.**

---

## 4. Recommendation for codeRAG MCP

### Scenario Analysis

| Use Case | Recommended Backend |
|----------|---------------------|
| **Development/Testing** | `memory://` (default) |
| **Local single-user** | `memory://` or embedded Redis |
| **Production critical** | Redis with persistence |
| **Multi-worker scaling** | Redis (required) |

### For codeRAG Ingestion Tasks

**Option A: In-Memory (Simple)**
```python
# No configuration needed - memory:// is default
@mcp.tool(task=True)
async def ingest_manifest(manifest_url: str, progress: Progress = Progress()):
    ...
```

**Pros:**
- Zero setup
- Works out of the box
- Fine for ingestion that completes before restarts

**Cons:**
- If server crashes during ingestion, task lost
- Single-process only (can't offload to worker)

---

**Option B: Embedded Redis (No External Server)**

Use a Python-based Redis that runs in-process:

```python
# Option: Use redis-py with embedded fakeredis for "persistent" memory
# Or: Use redislite (embedded Redis in Python)

# redislite example (separate package):
# pip install redislite
# FASTMCP_DOCKET_URL="redislite:///path/to/tasks.db"
```

**Note:** `redislite` is a third-party package that embeds actual Redis in Python. Not officially tested with FastMCP but should work since it provides real Redis API.

---

**Option C: Docker Redis (Recommended for Production)**
```bash
# Simple Docker setup
docker run -d --name redis -p 6379:6379 redis:7-alpine

# Configure
export FASTMCP_DOCKET_URL="redis://localhost:6379"
```

---

## 5. Configuration Summary

### Environment Variables

```bash
# Backend URL (default: memory://)
FASTMCP_DOCKET_URL=memory://             # In-memory (no server)
FASTMCP_DOCKET_URL=redis://localhost:6379 # Redis server
FASTMCP_DOCKET_URL=redis://localhost:6379/1 # Redis with DB number

# Worker configuration (Redis only)
FASTMCP_DOCKET__QUEUE_NAME=coderag_tasks
FASTMCP_DOCKET__WORKER_NAME=coderag_worker
FASTMCP_DOCKET__CONCURRENCY=4

# In .env files, use double underscore:
FASTMCP_DOCKET__URL=redis://localhost:6379
```

### Python Configuration

```python
# Not typically needed - environment variables suffice
# But can be set in FastMCP constructor:
mcp = FastMCP(
    "coderag-mcp",
    instructions=SERVER_INSTRUCTIONS,
    # Docket settings come from FASTMCP_DOCKET_* env vars
)
```

---

## 6. Practical Decision Tree

```
START: Need background tasks for codeRAG?
│
├─ Is this development/testing?
│   └─ YES → Use memory:// (default, zero setup)
│
├─ Is server restart likely during tasks?
│   └─ YES → Use Redis (task persistence)
│   └─ NO → memory:// acceptable
│
├─ Need horizontal scaling (multiple workers)?
│   └─ YES → Redis REQUIRED
│   └─ NO → memory:// acceptable
│
├─ Tasks longer than 60 seconds?
│   └─ YES → Redis recommended (better latency)
│   └─ NO → memory:// acceptable
│
└─ Production deployment?
    └─ YES → Redis with Docker/K8s
    └─ NO → memory:// acceptable
```

---

## 7. Quick Start for codeRAG

### Minimal Setup (In-Memory)

```python
# server.py - no changes needed to config
# Just add task=True to your ingestion tools

@mcp.tool(task=True)
async def ingest_manifest(
    manifest_url: str,
    progress: Progress = Progress(),
) -> str:
    """Ingest sources from manifest (background task)."""
    await progress.set_total(4)
    
    # Phase 1
    await progress.set_message("Fetching...")
    manifest = await fetch(manifest_url)
    await progress.increment()
    
    # ... continue phases ...
    
    return f"Ingested {count} sources"
```

**That's it - no Redis, no configuration, tasks run in-process.**

### Production Setup (Redis)

```bash
# 1. Start Redis
docker compose up -d redis

# 2. Configure environment
export FASTMCP_DOCKET_URL="redis://redis:6379"

# 3. Run server (embedded worker auto-starts)
fastmcp run server.py

# 4. (Optional) Add separate workers
fastmcp tasks worker server.py
```

---

## References

- **FastMCP Tasks Docs:** https://gofastmcp.com/servers/tasks.md
- **Docket GitHub:** https://github.com/PrefectHQ/docket (source shows fakeredis for memory://)
- **fakeredis:** https://github.com/cunla/fakeredis-py (in-memory Redis clone)
- **Settings:** https://gofastmcp.com/more/settings.md (FASTMCP_DOCKET__* env vars)

---

## Conclusion

**Yes, you can use in-memory backend with zero server setup.**

Set `FASTMCP_DOCKET_URL=memory://` (or just leave it as default) and your background tasks will run in-process using fakeredis. The trade-offs are:
- Tasks lost on restart
- Can't scale horizontally
- Slower pickup (~250ms vs ~10ms)

For codeRAG MCP ingestion, this is likely acceptable for development. For production where ingestion must complete reliably, consider Redis (even a simple Docker container).