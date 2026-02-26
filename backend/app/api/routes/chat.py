from __future__ import annotations

import json
import logging
import uuid
from typing import AsyncGenerator, Literal

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import AgentState, graph
from app.db.session import get_db
from app.services.audit_service import ActionType, log_audit_entry

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Request schema (response is now an SSE stream, not a Pydantic model)
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="The user's question or instruction.",
    )
    action_type: Literal["query", "summarize", "email"] = Field(
        default="query",
        description=(
            "Hint for the agent. 'query' for factual Q&A, 'summarize' for "
            "document summaries, 'email' to draft client communications."
        ),
    )
    document_ids: list[uuid.UUID] | None = Field(
        default=None,
        description=(
            "Optional allow-list of Document UUIDs to scope retrieval. "
            "When omitted, the full corpus is searched."
        ),
    )


# ---------------------------------------------------------------------------
# SSE helpers
# ---------------------------------------------------------------------------

# Human-readable labels emitted to the client for each LangGraph node.
_STEP_LABELS: dict[str, str] = {
    "agent":    "Analyzing your request",
    "retrieve": "Retrieving financial documents",
    "generate": "Generating response",
}


def _sse(payload: dict) -> str:
    """Encode a dict as a single SSE data frame (ends with double newline)."""
    return f"data: {json.dumps(payload)}\n\n"


# ---------------------------------------------------------------------------
# Streaming event generator
# ---------------------------------------------------------------------------

async def _stream_agent(
    request: ChatRequest,
    db: AsyncSession,
) -> AsyncGenerator[str, None]:
    """
    Async generator that drives the LangGraph agent via ``astream_events`` and
    yields SSE-formatted strings to the client:

    - ``{"type": "step",  "step": "<node>",  "label": "<human label>"}``
    - ``{"type": "token", "content": "<text chunk>"}``
    - ``{"type": "done",  "audit_id": "...", "action_type": "...",
          "retrieved_chunk_ids": [...]}``
    - ``{"type": "error", "detail": "<message>"}``  (on unhandled failure)
    """
    initial_state: AgentState = {
        "messages": [HumanMessage(content=request.query)],
        "retrieved_context": "",
        "retrieved_chunk_ids": [],
        "action_type": request.action_type,
    }
    config = {
        "configurable": {
            "db": db,
            "document_ids": request.document_ids,
        }
    }

    # Values captured from node-end events, used for the final audit log.
    action_type: str = request.action_type
    retrieved_chunk_ids: list[uuid.UUID] = []
    full_answer: str = ""
    # Guard: emit each node's step label only once even if the event fires
    # multiple times due to LangGraph internals.
    seen_nodes: set[str] = set()

    try:
        async for event in graph.astream_events(initial_state, config=config, version="v2"):
            event_type: str = event["event"]
            metadata: dict = event.get("metadata", {})
            # LangGraph v2 tags every event with the owning node under
            # metadata["langgraph_node"].
            lg_node: str = metadata.get("langgraph_node", "")

            # ── Node starts → tell the client which step is running ────────
            if (
                event_type == "on_chain_start"
                and lg_node in _STEP_LABELS
                and lg_node not in seen_nodes
            ):
                seen_nodes.add(lg_node)
                yield _sse({
                    "type":  "step",
                    "step":  lg_node,
                    "label": _STEP_LABELS[lg_node],
                })

            # ── LLM tokens from the generate node → stream to client ───────
            elif event_type == "on_chat_model_stream" and lg_node == "generate":
                chunk = event["data"].get("chunk")
                if chunk and hasattr(chunk, "content") and chunk.content:
                    token: str = chunk.content
                    full_answer += token
                    yield _sse({"type": "token", "content": token})

            # ── Node ends → harvest state needed for the audit log ─────────
            elif event_type == "on_chain_end":
                # LangGraph emits on_chain_end for internal edges/routers too,
                # where data["output"] can be a str, not a dict — guard first.
                raw_output = event["data"].get("output")
                output: dict = raw_output if isinstance(raw_output, dict) else {}
                if lg_node == "agent":
                    action_type = output.get("action_type", action_type)
                elif lg_node == "retrieve":
                    retrieved_chunk_ids = output.get("retrieved_chunk_ids", [])

    except Exception as exc:
        logger.exception("Agent streaming failed: %s", exc)
        yield _sse({"type": "error", "detail": str(exc)})
        return

    # ── Write audit log after streaming completes ──────────────────────────
    audit_id = str(uuid.uuid4())
    try:
        audit_entry = await log_audit_entry(
            db,
            user_query=request.query,
            llm_response=full_answer,
            action_type=action_type,  # type: ignore[arg-type]
            retrieved_document_ids=retrieved_chunk_ids,
        )
        if audit_entry:
            audit_id = str(audit_entry.id)
    except Exception as exc:
        logger.error("Audit log failed: %s", exc)

    yield _sse({
        "type":                "done",
        "audit_id":            audit_id,
        "action_type":         action_type,
        "retrieved_chunk_ids": [str(cid) for cid in retrieved_chunk_ids],
    })


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.post(
    "",
    status_code=status.HTTP_200_OK,
    summary="Stream a query through the financial advisor agent (SSE)",
    description=(
        "Runs the user query through the LangGraph agent pipeline and streams "
        "real-time progress via Server-Sent Events. "
        "Event types: ``step`` (node started), ``token`` (LLM output chunk), "
        "``done`` (final metadata + audit ID), ``error`` (on failure)."
    ),
    response_class=StreamingResponse,
)
async def chat_endpoint(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    return StreamingResponse(
        _stream_agent(request, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control":     "no-cache",
            "X-Accel-Buffering": "no",   # disable nginx proxy buffering
        },
    )
