"""
LangGraph state machine for the Financial Advisor RAG agent.

Graph topology
--------------

    START
      │
      ▼
  ┌──────┐   retrieve_financial_docs called?
  │agent │ ──────────── YES ─────────────────► ┌──────────┐
  └──────┘                                      │ retrieve │
      │                                         └────┬─────┘
      │ NO (direct answer or draft_email)            │
      ▼                                              ▼
  ┌──────────┐ ◄──────────────────────────── ┌──────────┐
  │ generate │                               │(join)    │
  └────┬─────┘                               └──────────┘
       │
       ▼
      END

Node responsibilities
---------------------
agent    — LLM bound with tools decides intent and how to retrieve.
retrieve — Async similarity search using the DB session from RunnableConfig.
generate — Final LLM call; also executes any pending draft_client_email calls.
"""
from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from app.agent.prompts import ROUTING_SYSTEM_PROMPT, build_system_prompt
from app.agent.tools import TOOLS, draft_client_email, retrieve_financial_docs
from app.llm.factory import get_llm_provider
from app.rag.pipeline import format_context, retrieve_context


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

class AgentState(TypedDict):
    # Full conversation history; add_messages reducer handles deduplication.
    messages: Annotated[list[BaseMessage], add_messages]
    # Formatted string of retrieved document chunks (fed into system prompt).
    retrieved_context: str
    # UUIDs of chunks surfaced during retrieval (written to audit log).
    retrieved_chunk_ids: list[uuid.UUID]
    # Classified intent: 'query' | 'summarize' | 'email'
    action_type: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_db(config: RunnableConfig) -> Any:
    """Pull the injected async DB session from LangGraph's config object."""
    db = config.get("configurable", {}).get("db")
    if db is None:
        raise RuntimeError(
            "No database session in graph config. "
            "Pass config={'configurable': {'db': session}} to ainvoke()."
        )
    return db


def _last_user_query(state: AgentState) -> str:
    """Return the most recent HumanMessage content."""
    for msg in reversed(state["messages"]):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


def _infer_action_type(state: AgentState) -> str:
    """
    Heuristically infer action type from the last human message.
    The agent_node can override this via the tool it chooses to call.
    """
    query = _last_user_query(state).lower()
    if any(kw in query for kw in ("email", "draft", "write to", "send")):
        return "email"
    if any(kw in query for kw in ("summarize", "summary", "tldr", "overview")):
        return "summarize"
    return "query"


# ---------------------------------------------------------------------------
# Node: agent
# ---------------------------------------------------------------------------

async def agent_node(state: AgentState, config: RunnableConfig) -> dict:
    """
    First node — LLM with bound tools.

    The LLM decides whether to:
    - Call ``retrieve_financial_docs`` (→ triggers the retrieve node)
    - Call ``draft_client_email`` directly (→ skips to generate)
    - Answer directly without any tool (→ skips to generate)

    The node also infers the action_type from the user's message so
    downstream nodes can tailor their prompts accordingly.
    """
    llm = get_llm_provider().get_chat_model()
    llm_with_tools = llm.bind_tools(TOOLS)

    messages: list[BaseMessage] = [
        SystemMessage(content=ROUTING_SYSTEM_PROMPT),
        *state["messages"],
    ]

    response: AIMessage = await llm_with_tools.ainvoke(messages)
    action_type = _infer_action_type(state)

    return {
        "messages": [response],
        "action_type": action_type,
    }


# ---------------------------------------------------------------------------
# Node: retrieve
# ---------------------------------------------------------------------------

async def retrieve_node(state: AgentState, config: RunnableConfig) -> dict:
    """
    Second node — async pgvector similarity search.

    Extracts the retrieval query from the LLM's ``retrieve_financial_docs``
    tool call (or falls back to the raw user query), fetches the top-K
    chunks, formats them into a context string, and emits a ToolMessage to
    close the open tool call so the LLM history remains valid.
    """
    db = _get_db(config)

    # Find the tool call made by agent_node
    tool_call_id: str = "retrieve-fallback"
    retrieval_query: str = _last_user_query(state)

    for msg in reversed(state["messages"]):
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                if tc["name"] == retrieve_financial_docs.name:
                    tool_call_id = tc["id"]
                    retrieval_query = tc["args"].get("query", retrieval_query)
                    break
        if retrieval_query != _last_user_query(state):
            break

    chunks = await retrieve_context(db=db, query=retrieval_query)
    formatted_context = format_context(chunks)
    chunk_ids = [c.chunk_id for c in chunks]

    # Close the open tool call so the conversation history is consistent.
    tool_msg = ToolMessage(
        content=f"Retrieved {len(chunks)} document chunk(s) for: {retrieval_query!r}",
        tool_call_id=tool_call_id,
    )

    return {
        "messages": [tool_msg],
        "retrieved_context": formatted_context,
        "retrieved_chunk_ids": chunk_ids,
    }


# ---------------------------------------------------------------------------
# Node: generate
# ---------------------------------------------------------------------------

async def generate_node(state: AgentState, config: RunnableConfig) -> dict:
    """
    Third node — final answer generation.

    Builds a context-grounded system prompt, calls the LLM, and handles any
    pending ``draft_client_email`` tool calls from the agent node by executing
    them directly (no additional LLM call needed for a pure formatting tool).
    """
    action_type = state.get("action_type", "query")
    context = state.get("retrieved_context", "")

    # Execute any pending draft_client_email tool calls from agent_node.
    email_tool_messages: list[ToolMessage] = []
    for msg in state["messages"]:
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                if tc["name"] == draft_client_email.name:
                    result: str = draft_client_email.invoke(tc["args"])
                    email_tool_messages.append(
                        ToolMessage(content=result, tool_call_id=tc["id"])
                    )

    llm = get_llm_provider().get_chat_model()
    system_prompt = build_system_prompt(context=context, action_type=action_type)

    # Build a clean message list: system + original human messages + any
    # completed tool results so the LLM sees a valid history.
    history: list[BaseMessage] = [SystemMessage(content=system_prompt)]
    for msg in state["messages"]:
        if isinstance(msg, HumanMessage):
            history.append(msg)

    if email_tool_messages:
        # Give the LLM the completed email draft to incorporate.
        history.extend(email_tool_messages)

    response: AIMessage = await llm.ainvoke(history)

    return_messages: list[BaseMessage] = []
    if email_tool_messages:
        return_messages.extend(email_tool_messages)
    return_messages.append(response)

    return {"messages": return_messages}


# ---------------------------------------------------------------------------
# Conditional routing
# ---------------------------------------------------------------------------

def _route_after_agent(
    state: AgentState,
) -> Literal["retrieve", "generate"]:
    """
    Route to ``retrieve`` if the LLM called ``retrieve_financial_docs``;
    otherwise skip straight to ``generate``.
    """
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and getattr(last, "tool_calls", None):
        for tc in last.tool_calls:
            if tc["name"] == retrieve_financial_docs.name:
                return "retrieve"
    return "generate"


# ---------------------------------------------------------------------------
# Graph compilation
# ---------------------------------------------------------------------------

def compile_graph():
    """
    Build and compile the Financial Advisor LangGraph.

    The compiled graph is a LangChain Runnable: call ``await graph.ainvoke()``
    with an initial ``AgentState`` dict and a config carrying the DB session::

        result = await graph.ainvoke(
            {"messages": [HumanMessage(content=query)],
             "retrieved_context": "",
             "retrieved_chunk_ids": [],
             "action_type": "query"},
            config={"configurable": {"db": db_session}},
        )
    """
    workflow = StateGraph(AgentState)

    workflow.add_node("agent", agent_node)
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("generate", generate_node)

    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges(
        "agent",
        _route_after_agent,
        {"retrieve": "retrieve", "generate": "generate"},
    )
    workflow.add_edge("retrieve", "generate")
    workflow.add_edge("generate", END)

    return workflow.compile()


# Module-level singleton — compiled once at import time, invoked per request.
graph = compile_graph()
