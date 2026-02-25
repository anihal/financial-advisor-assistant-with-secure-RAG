"""
LangChain tools available to the Financial Advisor agent.

Design note
-----------
``retrieve_financial_docs`` is intentionally defined as a *signal* tool: when
the LLM calls it, the graph's ``retrieve_node`` intercepts the tool call,
runs the actual async similarity search (with the request-scoped DB session),
and stores the results in graph state before proceeding to ``generate_node``.

This keeps the tool definition free of async DB dependencies while giving the
LLM a well-typed interface to express retrieval intent — and lets the LLM
write a semantically richer retrieval query than the raw user message.

``draft_client_email`` is a pure formatting tool with no external dependencies;
it is executed directly inside ``generate_node``.
"""
from __future__ import annotations

from langchain_core.tools import tool


# ---------------------------------------------------------------------------
# retrieve_financial_docs
# ---------------------------------------------------------------------------

@tool
def retrieve_financial_docs(query: str) -> str:
    """
    Search the indexed financial document database for content relevant to the
    query.

    Use this tool whenever the user's request requires:
    - Specific portfolio data, asset allocations, or account balances
    - Market information or economic data from stored reports
    - Regulatory guidance, compliance rules, or product documentation
    - Any factual claim that must be grounded in client documents

    Args:
        query: A concise, semantically rich search query optimised for
               vector similarity search (not a keyword search).

    Returns:
        A retrieval acknowledgement string.  The actual document chunks are
        fetched by the graph's retrieve_node and placed in agent state.
    """
    # The return value becomes a ToolMessage visible to the LLM.
    # The real retrieval is performed asynchronously by retrieve_node using
    # the DB session injected via RunnableConfig — see graph.py.
    return f"[Retrieval queued] Searching documents for: {query!r}"


# ---------------------------------------------------------------------------
# draft_client_email
# ---------------------------------------------------------------------------

@tool
def draft_client_email(
    recipient_name: str,
    subject: str,
    body: str,
    sender_name: str = "Your Financial Advisor",
) -> str:
    """
    Format a professional, compliance-aware email draft for client
    communication.

    This tool handles FORMATTING only — the caller is responsible for
    ensuring the body content is accurate and appropriate.

    Args:
        recipient_name: Full name or salutation for the client (e.g. "Ms. Chen").
        subject:        Email subject line.
        body:           Main body text of the email (plain prose, no HTML).
        sender_name:    Advisor's name or team name for the sign-off.

    Returns:
        A fully formatted email draft string with a mandatory AI disclaimer.
    """
    disclaimer = (
        "\n\n"
        "---\n"
        "⚠️  AI-GENERATED DRAFT — Please review carefully before sending.\n"
        "Ensure this communication complies with your firm's policies and\n"
        "applicable regulations, and is appropriate for this client relationship.\n"
        "---"
    )

    return (
        f"To: {recipient_name}\n"
        f"Subject: {subject}\n"
        f"\n"
        f"Dear {recipient_name},\n"
        f"\n"
        f"{body.strip()}\n"
        f"\n"
        f"Best regards,\n"
        f"{sender_name}"
        f"{disclaimer}"
    )


# ---------------------------------------------------------------------------
# Exported tool list (bound to the LLM in agent_node)
# ---------------------------------------------------------------------------

TOOLS = [retrieve_financial_docs, draft_client_email]
