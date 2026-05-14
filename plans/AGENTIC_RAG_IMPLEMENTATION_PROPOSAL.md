# Agentic RAG Implementation Proposal for codeRAG MCP

**Date:** 2026-05-13
**Scope:** Detailed implementation proposal for Tier 4 agentic RAG using LangGraph + langchain-mcp-adapters
**References:** NirDiamant/Agentic_RAG.ipynb, langchain-mcp-adapters docs, FastMCP patterns

---

## Executive Summary

codeRAG MCP's existing tools are **already agent-ready**. This proposal outlines wrapping them in a LangGraph orchestrator to enable multi-step research workflows. The implementation uses `langchain-mcp-adapters` as the official bridge library to convert MCP tools into LangGraph-compatible tools, requiring **no modifications to the existing codeRAG MCP server**.

**Key Architecture:**
```
User Query → LangGraph StateGraph → MCP Tool Calls → Multi-hop Reasoning → Synthesized Answer
            ↓
            codeRAG MCP Tools (via langchain-mcp-adapters):
            - search_examples → retrieval
            - browse_taxonomy → navigation
            - get_chunk → inspection
            - explain_search → reasoning
```

---

## 1. Current Architecture Analysis

### 1.1 Existing MCP Tools (Agent-Ready)

| Tool | Agent Purpose | LangGraph Role |
|------|---------------|----------------|
| `search_examples` | Primary retrieval | Main search tool |
| `browse_taxonomy` | Domain exploration | Navigation/discovery |
| `get_chunk` | Deep inspection | Detail extraction |
| `get_document` | Full context | Document analysis |
| `explain_search` | Match reasoning | Transparency/explanation |

**Why These Tools Work for Agentic RAG:**

1. **Rich filtering metadata** - domain, subdomain, framework, language, vendor, source_kind, topics
2. **Dual response modes** - `compact` (document-level) vs `full` (chunk-level)
3. **Built-in explanation** - `explain_search` returns SearchExplanation with intent, filters, candidates
4. **Relation expansion** - `include_related` enables multi-hop chunk discovery

### 1.2 Current Retrieval Flow (Tier 1.5)

```python
# Current single-shot retrieval (retrieval.py:43-88)
def search(query, filters, limit, mode, include_related):
    intent = classify_query(query)
    query_vector = embedder.embed_query(query)
    
    # 3 parallel branches
    hybrid_rows = store.search_hybrid(query, query_vector, filters, hybrid_limit)
    code_rows = store.search_code(query_vector, filters, code_limit) if intent == CODE else []
    concept_hits = store.search_concepts(query)
    
    # RRF-like accumulation
    candidates = accumulate(hybrid_rows, code_rows)
    
    # Relation expansion
    expanded = expand_candidates(candidates, concept_hits)
    
    # Cross-encoder rerank
    rerank_scores = reranker.score(query, candidates[:rerank_limit])
    
    return top_k_results
```

**Limitation:** Single retrieval step, no iterative refinement, no multi-hop exploration.

---

## 2. Proposed Architecture: LangGraph Agentic RAG

### 2.1 Core Pattern (from NirDiamant/Agentic_RAG.ipynb)

```python
from typing import TypedDict, Annotated, Sequence
from langchain_core.messages import BaseMessage
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    research_context: dict  # Custom state for codeRAG

def call_model(state: AgentState):
    """LLM decides next action based on tools and state"""
    messages = state["messages"]
    response = llm.bind_tools(tools).invoke(messages)
    return {"messages": [response]}

def should_continue(state: AgentState) -> str:
    """Route: tool call → tools, no tools → generate"""
    last_message = state["messages"][-1]
    if last_message.tool_calls:
        return "tools"
    return "generate"

builder = StateGraph(AgentState)
builder.add_node("agent", call_model)
builder.add_node("tools", ToolNode(tools))
builder.add_node("generate", generate_answer)

builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", should_continue, {"tools": "tools", "generate": "generate"})
builder.add_edge("tools", "agent")
builder.add_edge("generate", END)
```

### 2.2 Integration Pattern (langchain-mcp-adapters)

```python
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

# Connect to codeRAG MCP server
client = MultiServerMCPClient({
    "coderag": {
        "command": "coderag-mcp",  # or path to server
        "transport": "stdio"
    }
})

# Get all codeRAG tools as LangChain tools
async def get_coderag_tools():
    async with client:
        tools = await client.get_tools()
        # Returns: [search_examples, browse_taxonomy, get_chunk, get_document, explain_search]
    return tools
```

---

## 3. Implementation Design

### 3.1 Agentic Research Workflow

```mermaid
graph TD
    START[User Query] --> AGENT[LLM Agent]
    AGENT --> |analyze query| DECIDE{Route Decision}
    
    DECIDE --> |simple query| SEARCH[search_examples]
    DECIDE --> |explore domains| TAXONOMY[browse_taxonomy]
    DECIDE --> |multi-hop| DECOMPOSE[Query Decomposition]
    
    SEARCH --> |results found| EVAL{Enough Results?}
    TAXONOMY --> |domain selected| SEARCH
    DECOMPOSE --> |sub-queries| SEARCH
    
    EVAL --> |yes| INSPECT[get_chunk top 3]
    EVAL --> |no, refine| REWRITE[Query Rewrite]
    
    REWRITE --> SEARCH
    INSPECT --> EXPLAIN[explain_search]
    EXPLAIN --> SYNTHESIZE[Synthesize Answer]
    
    INSPECT --> |need more| AGENT
    SYNTHESIZE --> END[Final Response]
```

### 3.2 StateGraph Implementation

```python
# src/coderag_mcp/agent.py

from typing import TypedDict, Annotated, Sequence, Literal
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.memory import MemorySaver
from langchain_mcp_adapters.client import MultiServerMCPClient

# === State Definition ===

class CodeResearchState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    original_query: str
    research_goal: str
    retrieved_chunks: list[str]
    domains_explored: list[str]
    refinement_count: int
    final_answer: str | None

# === Nodes ===

async def research_agent(state: CodeResearchState, config: dict):
    """Main agent node - decides which tool to use next"""
    
    system_prompt = """You are a code research assistant with access to a curated code cookbook database.
    
    Available tools:
    - search_examples: Search for code examples with filters (domain, framework, language, topics)
    - browse_taxonomy: Explore available domains and subdomains
    - get_chunk: Get detailed content of a specific chunk
    - get_document: Get full document with all chunks
    - explain_search: Understand why results matched
    
    Research workflow:
    1. For complex queries, first browse_taxonomy to understand available domains
    2. Use search_examples with appropriate filters for retrieval
    3. Use get_chunk to inspect top results in detail
    4. If results insufficient, explain_search to debug, then refine query
    5. When satisfied, synthesize final answer
    
    Current research goal: {research_goal}
    Domains already explored: {domains_explored}
    Refinement attempts: {refinement_count}/3
    """
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{messages}")
    ])
    
    # Get tools from MCP
    tools = config["tools"]
    llm = config["llm"].bind_tools(tools)
    
    chain = prompt | llm
    response = await chain.ainvoke({
        "messages": state["messages"],
        "research_goal": state["research_goal"],
        "domains_explored": state["domains_explored"],
        "refinement_count": state["refinement_count"]
    })
    
    return {"messages": [response]}


async def synthesize_answer(state: CodeResearchState, config: dict):
    """Generate final synthesized answer from gathered context"""
    
    # Collect all retrieved content
    retrieved_content = []
    for msg in state["messages"]:
        if hasattr(msg, "tool_call_id") and msg.name == "get_chunk":
            retrieved_content.append(msg.content)
    
    synthesis_prompt = """Based on the research conducted, synthesize a comprehensive answer.
    
    Original query: {original_query}
    Research goal: {research_goal}
    
    Retrieved content:
    {retrieved_content}
    
    Provide a detailed answer that:
    1. Directly addresses the original query
    2. Cites specific examples from retrieved content (chunk_id references)
    3. Suggests related topics for further exploration if applicable
    """
    
    llm = config["llm"]
    response = await llm.ainvoke([
        HumanMessage(content=synthesis_prompt.format(
            original_query=state["original_query"],
            research_goal=state["research_goal"],
            retrieved_content="\n\n---\n\n".join(retrieved_content)
        ))
    ])
    
    return {
        "final_answer": response.content,
        "messages": [AIMessage(content=response.content)]
    }


def route_agent(state: CodeResearchState) -> Literal["tools", "synthesize", "refine"]:
    """Decide next action based on last message"""
    
    last_message = state["messages"][-1]
    
    # If tool calls present → execute tools
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tools"
    
    # If refinement limit exceeded → synthesize
    if state["refinement_count"] >= 3:
        return "synthesize"
    
    # If enough chunks retrieved (heuristic: 3+ get_chunk calls) → synthesize
    chunk_calls = sum(1 for msg in state["messages"] if hasattr(msg, "name") and msg.name == "get_chunk")
    if chunk_calls >= 3:
        return "synthesize"
    
    # Otherwise continue agent
    return "tools"


async def refinement_tracker(state: CodeResearchState) -> CodeResearchState:
    """Track refinements after tool execution"""
    
    # Check if last tool call was a search with different query
    last_tool = state["messages"][-1]
    if hasattr(last_tool, "name") and last_tool.name == "search_examples":
        # Check if query differs from original
        # This is a heuristic - could be more sophisticated
        return {"refinement_count": state["refinement_count"] + 1}
    
    return state


# === Graph Construction ===

async def build_research_graph(llm, mcp_client: MultiServerMCPClient):
    """Build the agentic research graph"""
    
    # Get tools from codeRAG MCP
    async with mcp_client:
        tools = await mcp_client.get_tools()
    
    config = {
        "llm": llm,
        "tools": tools
    }
    
    builder = StateGraph(CodeResearchState)
    
    # Add nodes
    builder.add_node("agent", research_agent)
    builder.add_node("tools", ToolNode(tools))
    builder.add_node("synthesize", synthesize_answer)
    
    # Add edges
    builder.add_edge(START, "agent")
    builder.add_conditional_edges(
        "agent",
        route_agent,
        {
            "tools": "tools",
            "synthesize": "synthesize",
        }
    )
    builder.add_edge("tools", "agent")
    builder.add_edge("synthesize", END)
    
    # Compile with memory checkpoint for state persistence
    checkpointer = MemorySaver()
    graph = builder.compile(checkpointer=checkpointer)
    
    return graph, config


# === Entry Point ===

async def research(query: str, llm, thread_id: str = None):
    """Execute agentic research workflow"""
    
    mcp_client = MultiServerMCPClient({
        "coderag": {
            "command": "coderag-mcp",
            "transport": "stdio"
        }
    })
    
    graph, config = await build_research_graph(llm, mcp_client)
    
    initial_state: CodeResearchState = {
        "messages": [HumanMessage(content=query)],
        "original_query": query,
        "research_goal": extract_research_goal(query),
        "retrieved_chunks": [],
        "domains_explored": [],
        "refinement_count": 0,
        "final_answer": None
    }
    
    # Stream execution
    async for event in graph.astream(initial_state, config=config, thread_id=thread_id):
        yield event
    
    return graph.get_state(thread_id).values["final_answer"]
```

### 3.3 Integration with Existing FastMCP Server

```python
# src/coderag_mcp/server.py (additions)

from fastmcp import FastMCP, Context
from .agent import research, build_research_graph
from langchain_openai import ChatOpenAI

mcp = FastMCP("coderag-mcp")

# ... existing tools ...

@mcp.tool()
async def agentic_research(
    query: str,
    research_goal: str | None = None,
    ctx: Context | None = None
) -> dict:
    """
    Execute multi-step agentic research workflow.
    
    This tool uses LangGraph orchestration to:
    1. Explore taxonomy for relevant domains
    2. Search with refined filters
    3. Inspect top results in detail
    4. Explain match reasoning
    5. Synthesize comprehensive answer
    
    Args:
        query: The research query
        research_goal: Optional explicit goal (auto-extracted if None)
    
    Returns:
        Synthesized answer with chunk references and research trace
    """
    if ctx:
        await ctx.info(f"Starting agentic research: {query}")
    
    llm = ChatOpenAI(model="gpt-4-turbo", temperature=0)
    
    try:
        answer = await research(
            query=query,
            llm=llm,
            research_goal=research_goal or extract_research_goal(query)
        )
        
        if ctx:
            await ctx.info("Research completed")
        
        return {
            "status": "success",
            "answer": answer,
            "query": query,
            "research_goal": research_goal
        }
    except Exception as e:
        if ctx:
            await ctx.error(f"Research failed: {e}")
        return {
            "status": "error",
            "error": str(e),
            "query": query
        }


@mcp.tool()
async def compare_implementations(
    query: str,
    frameworks: list[str],
    ctx: Context | None = None
) -> dict:
    """
    Compare implementations across multiple frameworks.
    
    Uses agentic workflow to:
    1. Search for each framework's implementation
    2. Extract key patterns from each
    3. Generate structured comparison
    
    Args:
        query: The implementation pattern to compare (e.g., "error handling")
        frameworks: List of frameworks to compare (e.g., ["fastapi", "django", "flask"])
    
    Returns:
        Structured comparison table with code examples
    """
    if ctx:
        await ctx.info(f"Comparing {query} across {frameworks}")
    
    # Multi-branch research
    research_tasks = [
        agentic_research(
            query=f"{query} in {framework}",
            research_goal=f"Find {query} patterns in {framework}",
            ctx=ctx
        )
        for framework in frameworks
    ]
    
    results = await asyncio.gather(*research_tasks)
    
    # Synthesize comparison
    llm = ChatOpenAI(model="gpt-4-turbo", temperature=0)
    comparison_prompt = """Compare these implementations of {query}:
    
    {framework_results}
    
    Create a comparison table:
    - Approach differences
    - Code patterns
    - Trade-offs
    """
    
    comparison = await llm.ainvoke(
        HumanMessage(content=comparison_prompt.format(
            query=query,
            framework_results=json.dumps(results, indent=2)
        ))
    )
    
    return {
        "status": "success",
        "comparison": comparison.content,
        "framework_results": results
    }
```

---

## 4. Implementation Phases

### Phase 1: Foundation (Week 1)

**Objective:** Minimal LangGraph integration with existing MCP

| Task | File | Effort |
|------|------|--------|
| Install langchain-mcp-adapters | `pyproject.toml` | Low |
| Create agent.py with StateGraph | `src/coderag_mcp/agent.py` | Medium |
| Add agentic_research MCP tool | `src/coderag_mcp/server.py` | Medium |
| Basic graph: agent → tools → synthesize | `agent.py` | Medium |
| Unit tests for graph execution | `tests/test_agent.py` | Medium |

**Dependencies:**
```toml
[project.dependencies]
langchain-mcp-adapters = ">=0.1.0"
langgraph = ">=0.2.0"
langchain-openai = ">=0.3.0"
```

### Phase 2: Workflow Enhancement (Week 2)

**Objective:** Add multi-hop reasoning and refinement

| Task | File | Effort |
|------|------|--------|
| Add browse_taxonomy routing | `agent.py` | Low |
| Implement query refinement logic | `agent.py` | Medium |
| Add explain_search for debugging | `agent.py` | Low |
| Implement refinement_count limit | `agent.py` | Low |
| Add checkpointing for state persistence | `agent.py` | Low |

### Phase 3: Advanced Workflows (Week 3)

**Objective:** Specialized research workflows

| Task | File | Effort |
|------|------|--------|
| Add compare_implementations tool | `server.py` | Medium |
| Add multi-framework parallel research | `agent.py` | Medium |
| Add code pattern synthesis | `agent.py` | Medium |
| Add citation formatting | `agent.py` | Low |

### Phase 4: Evaluation & Optimization (Week 4)

**Objective:** Measure and improve agentic RAG quality

| Task | File | Effort |
|------|------|--------|
| Create agent eval dataset | `evals/agent_gold.json` | Medium |
| Add latency tracking (P50/P95) | `agent.py` | Low |
| Measure answer quality vs baseline | `tests/test_agent_quality.py` | Medium |
| Optimize tool call sequence | `agent.py` | Medium |
| Add streaming for long research | `agent.py` | Medium |

---

## 5. File Structure

```
src/coderag_mcp/
├── agent.py              # LangGraph StateGraph implementation
│   ├── CodeResearchState
│   ├── research_agent()
│   ├── synthesize_answer()
│   ├── route_agent()
│   ├── build_research_graph()
│   └── research()
├── server.py             # FastMCP entry (existing + agentic tools)
│   ├── agentic_research()
│   └── compare_implementations()
├── retrieval.py          # Existing retriever (unchanged)
├── store.py              # Existing LanceDB store (unchanged)
├── embeddings.py         # Existing embeddings (unchanged)
├── rerankers.py          # Existing rerankers (unchanged)
└── config.py             # Add agent config settings

tests/
├── test_agent.py         # Graph execution tests
├── test_agent_quality.py # Answer quality benchmarks
└── fixtures/
    └── agent_gold.json   # Golden Q&A for evaluation

evals/
└── agent_gold.json       # Multi-hop research test cases
```

---

## 6. Configuration Settings

```python
# src/coderag_mcp/config.py (additions)

@dataclass
class AgentSettings:
    # LLM configuration
    agent_llm_model: str = os.getenv("CODERAG_AGENT_LLM", "gpt-4-turbo")
    agent_llm_temperature: float = float(os.getenv("CODERAG_AGENT_TEMPERATURE", "0.0"))
    
    # Workflow limits
    max_refinements: int = int(os.getenv("CODERAG_MAX_REFINEMENTS", "3"))
    min_chunks_for_synthesis: int = int(os.getenv("CODERAG_MIN_CHUNKS", "3"))
    max_tool_calls: int = int(os.getenv("CODERAG_MAX_TOOL_CALLS", "10"))
    
    # Timeout
    agent_timeout_seconds: float = float(os.getenv("CODERAG_AGENT_TIMEOUT", "60"))
    
    # Checkpointing
    use_memory_checkpoint: bool = os.getenv("CODERAG_MEMORY_CHECKPOINT", "true").lower() == "true"
```

---

## 7. Expected Query Patterns

### Simple Queries (Direct Path)

```
Query: "How do I use LanceDB hybrid search?"
→ Intent: GENERAL
→ Tool: search_examples(domain="vector_db", framework="lancedb")
→ Result: Top 3 examples
→ Synthesis: Direct answer with code snippets
```

### Multi-hop Queries (Agentic Path)

```
Query: "Compare FastAPI and Django error handling patterns"
→ Intent: COMPARISON
→ Tools:
   1. browse_taxonomy() → discover available frameworks
   2. search_examples(domain="web_api", framework="fastapi", topics=["error_handling"])
   3. search_examples(domain="web_api", framework="django", topics=["error_handling"])
   4. get_chunk() for top FastAPI result
   5. get_chunk() for top Django result
   6. explain_search() for match reasoning
→ Synthesis: Comparison table with patterns
```

### Research Queries (Deep Exploration)

```
Query: "What are best practices for RAG evaluation?"
→ Intent: RESEARCH
→ Tools:
   1. browse_taxonomy() → find relevant domains
   2. search_examples(domain="ai_ml", topics=["rag", "evaluation"])
   3. get_chunk() for 5 top results
   4. explain_search() to debug coverage
   5. refine: search_examples(topics=["ragas", "metrics"])
   6. get_chunk() for refined results
→ Synthesis: Comprehensive guide with citations
```

---

## 8. Latency Analysis

| Query Type | Tool Calls | Estimated Latency |
|------------|------------|-------------------|
| Simple | 2 (search + synthesize) | +0.5s over baseline |
| Multi-hop (2 domains) | 6-8 | +5-10s |
| Deep research | 10-15 | +15-25s |

**Optimization Strategies:**
1. **Parallel execution** - Use `asyncio.gather` for multi-framework searches
2. **Streaming** - Stream intermediate results to user
3. **Caching** - Cache taxonomy/browse results (static)
4. **Early termination** - Stop when min_chunks_for_synthesis reached

---

## 9. Evaluation Plan

### 9.1 Golden Dataset Structure

```json
{
  "test_cases": [
    {
      "id": "multi-hop-001",
      "query": "Compare React and Vue state management patterns",
      "expected_tools": ["browse_taxonomy", "search_examples", "get_chunk", "get_chunk"],
      "expected_domains": ["frontend", "frontend"],
      "expected_frameworks": ["react", "vue"],
      "expected_chunks": 4,
      "evaluation_criteria": {
        "coverage": "Both frameworks covered",
        "depth": "Code patterns extracted",
        "synthesis": "Comparison table present"
      }
    },
    {
      "id": "research-001",
      "query": "Best practices for vector database indexing",
      "expected_tools": ["search_examples", "get_chunk", "explain_search", "search_examples"],
      "expected_refinement": true,
      "evaluation_criteria": {
        "recall": "Multiple approaches covered",
        "precision": "Relevant examples only",
        "synthesis": "Actionable recommendations"
      }
    }
  ]
}
```

### 9.2 Metrics

| Metric | Description | Target |
|--------|-------------|--------|
| **Tool sequence accuracy** | Correct tool ordering | >85% |
| **Domain coverage** | Relevant domains explored | >90% |
| **Chunk recall** | Gold chunks retrieved | >75% |
| **Answer completeness** | All query aspects addressed | >80% |
| **Latency P95** | Worst-case response time | <30s |

---

## 10. Alternative Approaches Considered

### 10.1 LangGraph vs Custom Orchestrator

| Approach | Pros | Cons |
|----------|------|------|
| **LangGraph** (recommended) | Declarative, checkpointing, visualization, tool nodes built-in | New dependency |
| **Custom Python loop** | No new deps, full control | No checkpointing, verbose, harder testing |
| **LlamaIndex ReActAgent** | Mature agent patterns | Different ecosystem, less MCP-native |

**Decision:** LangGraph chosen for MCP-native integration via `langchain-mcp-adapters`.

### 10.2 In-Process vs External MCP Connection

| Approach | Pros | Cons |
|----------|------|------|
| **In-process tool calls** (alternative) | Lower latency, shared state | Requires refactoring existing tools |
| **External MCP via adapters** (recommended) | No code changes, isolation, works with any MCP client | Slight latency overhead |

**Decision:** External MCP connection via `langchain-mcp-adapters` preserves existing server architecture.

---

## 11. Dependencies & Requirements

### 11.1 Python Packages

```toml
[project.optional-dependencies]
agent = [
    "langchain-mcp-adapters>=0.1.0",
    "langgraph>=0.2.0",
    "langchain-openai>=0.3.0",
    "langchain-core>=0.3.0",
]
```

### 11.2 Environment Variables

```bash
# Agent LLM
CODERAG_AGENT_LLM=gpt-4-turbo
CODERAG_AGENT_TEMPERATURE=0.0

# Workflow limits
CODERAG_MAX_REFINEMENTS=3
CODERAG_MIN_CHUNKS=3
CODERAG_MAX_TOOL_CALLS=10

# Timeout
CODERAG_AGENT_TIMEOUT=60

# Optional: Different LLM provider
CODERAG_AGENT_LLM_PROVIDER=openai  # or anthropic, local
```

---

## 12. Summary

**Implementation Approach:**
1. Use `langchain-mcp-adapters` to wrap existing codeRAG MCP tools
2. Build LangGraph StateGraph with agent → tools → synthesize workflow
3. Add `agentic_research` MCP tool as entry point
4. Implement multi-hop reasoning via refinement loop
5. Add specialized workflows (compare_implementations)

**No Changes to Existing Architecture:**
- Retrieval pipeline unchanged
- LanceDB store unchanged
- Embeddings/rerankers unchanged
- Existing MCP tools unchanged

**New Capabilities:**
- Multi-step research workflows
- Query refinement based on explain_search
- Cross-framework comparison
- Stateful checkpointing for long research
- Structured synthesis with citations

---

**Next Steps:**
1. Review proposal and approve architecture
2. Phase 1 implementation: basic LangGraph integration
3. Create golden eval dataset for agent quality testing
4. Iterative optimization based on latency and quality metrics

---

**Report generated by Claude Code**
**References:** NirDiamant/RAG_Techniques, langchain-mcp-adapters docs, LangGraph documentation