from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import AgentState, graph
from app.db.session import get_db
from app.services.audit_service import ActionType, log_audit_entry

router = APIRouter()


# ---------------------------------------------------------------------------
# Request / response schemas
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


class ChatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    answer: str = Field(description="Final response from the agent.")
    action_type: str = Field(description="Classified action type.")
    retrieved_chunk_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="UUIDs of DocumentChunks used to ground the answer.",
    )
    audit_id: uuid.UUID = Field(description="ID of the created AuditLog entry.")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_final_answer(state: AgentState) -> str:
    """
    Walk the message history in reverse and return the last AIMessage that
    is not an intermediate tool-routing response (i.e. has no pending tool
    calls attached).
    """
    for msg in reversed(state["messages"]):
        if isinstance(msg, AIMessage) and not getattr(msg, "tool_calls", None):
            return str(msg.content)
    # Fallback: take the last message content regardless of type.
    last = state["messages"][-1]
    return str(last.content) if state["messages"] else ""


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a query to the financial advisor agent",
    description=(
        "Runs the user query through the LangGraph agent pipeline: "
        "intent classification → document retrieval → grounded response "
        "generation. Every interaction is written to the audit log."
    ),
)
async def chat_endpoint(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
) -> ChatResponse:
    # ── Build initial graph state ───────────────────────────────────────────
    initial_state: AgentState = {
        "messages": [HumanMessage(content=request.query)],
        "retrieved_context": "",
        "retrieved_chunk_ids": [],
        "action_type": request.action_type,
    }

    # ── Run the graph ───────────────────────────────────────────────────────
    try:
        result: AgentState = await graph.ainvoke(
            initial_state,
            # Inject the request-scoped async DB session so retrieve_node
            # can call similarity_search without importing a global session.
            config={
                "configurable": {
                    "db": db,
                    # Pass document_ids for scoped retrieval (optional).
                    "document_ids": request.document_ids,
                }
            },
        )
    except Exception as exc:
        import logging, traceback
        logging.getLogger(__name__).error(
            "Agent execution failed:\n%s", traceback.format_exc()
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent execution failed: {exc}",
        )

    # ── Extract outputs ─────────────────────────────────────────────────────
    answer = _extract_final_answer(result)
    action_type: ActionType = result.get("action_type", request.action_type)  # type: ignore[assignment]
    retrieved_ids: list[uuid.UUID] = result.get("retrieved_chunk_ids", [])

    # ── Audit log ───────────────────────────────────────────────────────────
    try:
        audit_entry = await log_audit_entry(
            db,
            user_query=request.query,
            llm_response=answer,
            action_type=action_type,
            retrieved_document_ids=retrieved_ids,
        )
    except Exception as exc:
        # Audit failure must not break the user-facing response.
        # Log and continue; the response is still returned.
        import logging
        logging.getLogger(__name__).error("Audit log failed: %s", exc)
        audit_entry = None  # type: ignore[assignment]

    return ChatResponse(
        answer=answer,
        action_type=action_type,
        retrieved_chunk_ids=retrieved_ids,
        audit_id=audit_entry.id if audit_entry else uuid.uuid4(),
    )
