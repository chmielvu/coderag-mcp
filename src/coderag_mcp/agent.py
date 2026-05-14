"""
Agentic RAG research agent — Phased pipeline with forced inspection.

Graph architecture:
  1. agent_search     → proposes search/browse (LLM with all tools)
  2. tools            → executes search/browse
  3. route_after_agent→ if no tool calls (direct answer) → skip to synthesize
  4. inspect          → forced get_chunk reading of search results
  5. route_after_tools→ if search/browse ran → force inspect
  6. agent_inspect    → proposes get_chunk calls (forced)
  7. tools            → executes get_chunk
  8. route_after_inspect → decide: continue search or synthesize

The key insight: after a search_examples tool result lands, ALWAYS force
get_chunk before letting the agent propose another search. This prevents
the agent from endlessly searching without reading results.

Bug fixes applied:
  - route_after_agent: checks for tool_calls; direct answers route to synthesize
  - route_after_tools: differentiates search/browse vs get_chunk only
  - route_after_inspect: detects empty results to break infinite loops
  - synthesize_node: clear fallback when no relevant content found
  - Retry logic with exponential backoff for transient LLM/network errors
  - Optional LangSmith tracing via LANGCHAIN_API_KEY + LANGSMITH_TRACING
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Annotated, Any, Callable, Literal, Sequence

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import StructuredTool
from langgraph.graph.message import add_messages
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from typing_extensions import TypedDict

from .service import CodeRAGService
from .tool_builder import build_research_tools

logger = logging.getLogger(__name__)

OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY")
DEFAULT_MODEL = os.getenv("CODERAG_AGENT_MODEL", "deepseek-v4-flash")
DEFAULT_TIMEOUT = float(os.getenv("CODERAG_AGENT_TIMEOUT", "120"))
_CHUNK_ID_RE = re.compile(r"\[([a-f0-9]{16})\]")
_MAX_ITERATIONS = 6

# ── LangSmith tracing (opt-in via env) ──────────────────────────────
_LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY", "")
LANGSMITH_TRACING = os.getenv("LANGSMITH_TRACING", "false").lower() in (
    "1",
    "true",
    "yes",
)


def _get_langsmith_callbacks() -> list:
    """Initialize LangSmith tracing if enabled via env vars.

    Tracing is auto-activated by setting LANGCHAIN_API_KEY and
    LANGCHAIN_TRACING_V2=true in the environment — no explicit
    callbacks needed at the graph level.
    """
    if not (LANGSMITH_TRACING and _LANGCHAIN_API_KEY):
        return []
    try:
        import langsmith  # noqa: F401

        os.environ.setdefault("LANGCHAIN_API_KEY", _LANGCHAIN_API_KEY)
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
        logger.info("LangSmith tracing enabled (project: coderag-agent)")
        return []  # auto-tracing handles everything
    except ImportError:
        logger.warning(
            "langsmith package not installed; skipping LangSmith tracing. "
            "Install with: pip install langsmith"
        )
        return []
    except Exception:
        logger.exception("Failed to initialize LangSmith tracing")
        return []


# ── Retry helper ────────────────────────────────────────────────────
_TRANSIENT_ERROR_KEYWORDS = (
    "network",
    "timeout",
    "connection",
    "reset",
    "refused",
    "429",
    "rate limit",
    "gateway",
    "unavailable",
)


def _should_retry(error: Exception) -> bool:
    msg = str(error).lower()
    return any(kw in msg for kw in _TRANSIENT_ERROR_KEYWORDS)


async def _invoke_with_retry(
    model: ChatOllama,
    messages: list[BaseMessage],
    max_retries: int = 3,
) -> AIMessage:
    """Invoke LLM with exponential backoff on transient errors."""
    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            return model.invoke(messages)
        except Exception as exc:
            last_error = exc
            if attempt < max_retries - 1 and _should_retry(exc):
                wait = 2**attempt
                logger.warning(
                    "LLM invoke failed (attempt %d/%d), retrying in %ds: %s",
                    attempt + 1,
                    max_retries,
                    wait,
                    exc,
                )
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"LLM invoke failed after {max_retries} retries") from last_error


# ── Typed state ─────────────────────────────────────────────────────
class ResearchState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    original_query: str
    last_tool_used: str
    iteration_count: int
    final_answer: str | None


# ── System prompt ───────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a code research agent accessing curated Python code cookbooks.

Frameworks: fastmcp, langchain, lightrag, nvidia-rag. All examples are Python.
Domains: agent-systems, data, retrieval (subdomains: coders, mcp, tool-calling,
api-design, data-science, devops, chunking, evaluation, etc.)

You have 4 tools:
- search_examples(query, filters...) → finds relevant code chunks
- browse_taxonomy() → lists available domains/frameworks
- get_chunk(chunk_id) → reads FULL chunk content (summary, code, metadata)
- explain_search(query) → debugs why results matched

PROTOCOL:
1. First search to find relevant chunks
2. Read every result via get_chunk
3. Only answer after reading 2+ chunks
4. Cite [chunk_id] for every example
5. Never fabricate code
"""


# ── Utility functions ───────────────────────────────────────────────
def _extract_chunk_ids(text: str) -> list[str]:
    return [m.group(1) for m in _CHUNK_ID_RE.finditer(text)]


def _scan_retrieved_from_messages(
    messages: Sequence[BaseMessage],
) -> tuple[list[str], list[str]]:
    """Extract chunk IDs from search_examples and get_chunk tool messages."""
    all_ids: list[str] = []
    inspected_ids: list[str] = []
    seen: set[str] = set()

    for msg in messages:
        if isinstance(msg, ToolMessage):
            content = str(msg.content)
            if msg.name == "search_examples":
                for cid in _extract_chunk_ids(content):
                    if cid not in seen:
                        seen.add(cid)
                        all_ids.append(cid)
            elif msg.name == "get_chunk" and "not found" not in content[:100].lower():
                for cid in _extract_chunk_ids(content):
                    if cid not in seen:
                        seen.add(cid)
                        inspected_ids.append(cid)
    return all_ids, inspected_ids


def _latest_tool_names(state: ResearchState) -> set[str]:
    """Extract tool names from the most recent batch of ToolMessages."""
    names: set[str] = set()
    for msg in reversed(state["messages"]):
        if isinstance(msg, ToolMessage):
            if msg.name is not None:
                names.add(msg.name)
        elif isinstance(msg, AIMessage):
            # Stop at the AI message that initiated the tool calls
            break
    return names


def _build_search_prompt(state: ResearchState) -> str:
    all_ids, inspected_ids = _scan_retrieved_from_messages(state["messages"])
    iteration = state.get("iteration_count", 0)

    parts = [f"Query: {state['original_query']}"]
    parts.append(f"Iteration: {iteration}")

    if inspected_ids:
        parts.append(f"Chunks fully read: {inspected_ids}")
    if all_ids:
        unread = [cid for cid in all_ids if cid not in inspected_ids]
        if unread:
            parts.append(f"Unread chunk IDs: {unread}")
            parts.append("Call get_chunk on these before searching again.")
        else:
            parts.append(
                "All found chunks have been read. Search for more or synthesize."
            )

    return "\n".join(parts)


def _build_synthesize_prompt(state: ResearchState) -> str:
    all_ids, inspected_ids = _scan_retrieved_from_messages(state["messages"])
    return f"""Query: {state["original_query"]}
Chunks found: {len(all_ids)}, Inspected: {len(inspected_ids)}

Answer the query using only the content from get_chunk calls in the conversation.
Cite [chunk_id] for every example. If no relevant content was found, state this clearly."""


# ── Graph builder ───────────────────────────────────────────────────
def _build_graph(tools: list[StructuredTool]):
    llm = _create_llm()
    model_with_tools = llm.bind_tools(tools)

    get_chunk_tool = next(t for t in tools if t.name == "get_chunk")
    llm_get_chunk = llm.bind_tools(
        [get_chunk_tool],
        tool_choice={"type": "function", "function": {"name": "get_chunk"}},
    )

    def agent_search(state: ResearchState) -> dict:
        """Phase 1: Agent decides what to search, browse, or answer directly."""
        prompt = _build_search_prompt(state)
        messages = list(state["messages"])
        if not any(isinstance(m, SystemMessage) for m in messages):
            messages.insert(0, SystemMessage(content=SYSTEM_PROMPT))
        messages.append(
            HumanMessage(content=f"<search_phase>\n{prompt}\n</search_phase>")
        )

        t0 = time.perf_counter()
        response = model_with_tools.invoke(messages)
        logger.info(
            "agent_search: %.2fs tools=%s",
            time.perf_counter() - t0,
            [tc.get("name", "?") for tc in getattr(response, "tool_calls", None) or []],
        )
        tool_names = [
            tc.get("name", "") for tc in getattr(response, "tool_calls", None) or []
        ]
        return {
            "messages": [response],
            "iteration_count": state.get("iteration_count", 0) + 1,
            "last_tool_used": tool_names[0] if tool_names else "",
        }

    def route_after_agent(state: ResearchState) -> Literal["tools", "synthesize"]:
        """If agent issued tool calls → run tools. Otherwise → synthesize directly."""
        for msg in reversed(state["messages"]):
            if isinstance(msg, AIMessage) and msg.tool_calls:
                return "tools"
        logger.info("route: agent gave direct answer → synthesize")
        return "synthesize"

    def agent_inspect(state: ResearchState) -> dict:
        """Phase 3: Agent (forced) inspects searched results via get_chunk."""
        prompt = "After the search above, read the results deeply using get_chunk."
        messages = list(state["messages"])
        messages.append(
            HumanMessage(content=f"<inspect_phase>\n{prompt}\n</inspect_phase>")
        )

        t0 = time.perf_counter()
        response = llm_get_chunk.invoke(messages)
        logger.info("agent_inspect: %.2fs", time.perf_counter() - t0)
        return {
            "messages": [response],
            "iteration_count": state.get("iteration_count", 0) + 1,
            "last_tool_used": "get_chunk",
        }

    def route_after_tools(
        state: ResearchState,
    ) -> Literal["force_inspect", "synthesize"]:
        """After tools execute: force inspection unless only get_chunk was called."""
        names = _latest_tool_names(state)
        if not names or names <= {"get_chunk"}:
            logger.info("route: no search/browse tools called → synthesize")
            return "synthesize"
        logger.info("route: search/browse tools called → force_inspect")
        return "force_inspect"

    def route_after_inspect(
        state: ResearchState,
    ) -> Literal["agent_search", "synthesize", "__end__"]:
        """Decide whether to continue searching or synthesize the final answer."""
        all_ids, inspected_ids = _scan_retrieved_from_messages(state["messages"])
        iteration = state.get("iteration_count", 0)

        if iteration >= _MAX_ITERATIONS:
            logger.info("route: max_iter (%d) → synthesize", _MAX_ITERATIONS)
            return "synthesize"

        if not all_ids:
            logger.info("route: no chunks found → synthesize to avoid spin")
            return "synthesize"

        if len(inspected_ids) >= 2 and len(inspected_ids) >= len(all_ids) * 0.5:
            logger.info(
                "route: %d inspected (>= 50%% of %d) → synthesize",
                len(inspected_ids),
                len(all_ids),
            )
            return "synthesize"

        logger.info(
            "route: %d searched, %d inspected → search more",
            len(all_ids),
            len(inspected_ids),
        )
        return "agent_search"

    def synthesize_node(state: ResearchState) -> dict:
        """Generate final answer; falls back clearly when no content was found."""
        all_ids, inspected_ids = _scan_retrieved_from_messages(state["messages"])
        has_content = bool(inspected_ids)

        if has_content:
            prompt = _build_synthesize_prompt(state)
        else:
            prompt = (
                f"Query: {state['original_query']}\n\n"
                "No relevant code examples were found in the knowledge base for this query. "
                "Provide a helpful response explaining that no matching examples exist and "
                "suggest alternative search terms or domains the user might explore."
            )

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            *state["messages"],
            HumanMessage(content=prompt),
        ]
        t0 = time.perf_counter()
        response = llm.invoke(messages)
        logger.info(
            "synthesize: %.2fs answer=%d",
            time.perf_counter() - t0,
            len(str(response.content)),
        )
        return {"final_answer": str(response.content), "messages": [response]}

    builder = StateGraph(ResearchState)
    builder.add_node("agent_search", agent_search)
    builder.add_node("tools", ToolNode(tools))
    builder.add_node("inspect", agent_inspect)
    builder.add_node("synthesize", synthesize_node)

    builder.add_edge(START, "agent_search")

    # After agent decides: route to tools or directly to synthesize
    builder.add_conditional_edges(
        "agent_search",
        route_after_agent,
        {
            "tools": "tools",
            "synthesize": "synthesize",
        },
    )

    # After tool execution: detect what ran, force inspection for search/browse
    builder.add_conditional_edges(
        "tools",
        route_after_tools,
        {
            "force_inspect": "inspect",
            "synthesize": "synthesize",
        },
    )

    # After inspection: decide to continue or synthesize
    builder.add_conditional_edges(
        "inspect",
        route_after_inspect,
        {
            "agent_search": "agent_search",
            "synthesize": "synthesize",
            "__end__": END,
        },
    )

    builder.add_edge("synthesize", END)

    # Build callbacks (LangSmith tracing if enabled)
    callbacks = _get_langsmith_callbacks()

    return builder.compile(checkpointer=MemorySaver(), config={"callbacks": callbacks})


# ── LLM creation ────────────────────────────────────────────────────
def _create_llm() -> ChatOllama:
    if not OLLAMA_API_KEY:
        raise ValueError("OLLAMA_API_KEY is required for agentic RAG")
    return ChatOllama(
        model=DEFAULT_MODEL,
        base_url="https://ollama.com",
        temperature=0,
        timeout=DEFAULT_TIMEOUT,
        client_kwargs={"headers": {"Authorization": f"Bearer {OLLAMA_API_KEY}"}},
    )


# ── Public entry point ─────────────────────────────────────────────
async def execute_research(
    query: str,
    service: CodeRAGService,
    max_iterations: int | None = None,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Execute multi-step agentic research with LangGraph + Ollama Cloud.

    Args:
        query: Natural language research query
        service: CodeRAGService instance for tool access
        max_iterations: Override for max refinement iterations
        thread_id: Optional conversation thread ID

    Returns:
        dict with answer, chunk IDs, timing, and iteration count
    """
    from .tool_builder import build_research_tools

    tools = build_research_tools(service)
    graph = _build_graph(tools)

    if max_iterations is not None:
        # Patch _MAX_ITERATIONS for this run (module-level constant)
        global _MAX_ITERATIONS  # noqa: PLW0603
        _MAX_ITERATIONS = max_iterations

    if thread_id is None:
        thread_id = f"research-{hash(query) & 0xFFFFFFFF:08x}"

    initial_state: ResearchState = {
        "messages": [HumanMessage(content=query)],
        "original_query": query,
        "last_tool_used": "",
        "iteration_count": 0,
        "final_answer": None,
    }

    t0 = time.perf_counter()
    result = await graph.ainvoke(
        initial_state, {"configurable": {"thread_id": thread_id}}
    )
    dt = time.perf_counter() - t0

    final_answer = str(result.get("final_answer", ""))
    all_ids, inspected = _scan_retrieved_from_messages(result.get("messages", []))

    logger.info(
        "execute_research: %.1fs retrieved=%d inspected=%d answer=%d",
        dt,
        len(all_ids),
        len(inspected),
        len(final_answer),
    )

    return {
        "answer": final_answer or _last_ai_content(result.get("messages", [])),
        "chunks_retrieved": all_ids,
        "chunks_inspected": inspected,
        "iterations": result.get("iteration_count", 0),
        "elapsed_seconds": round(dt, 2),
        "thread_id": thread_id,
    }


def _last_ai_content(messages: Sequence[BaseMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and msg.content:
            return str(msg.content)
    return ""
