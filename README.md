# AI Financial Advisor Assistant with Secure RAG

An enterprise-grade, locally-hosted Generative AI tool designed for financial advisors. This system securely ingests financial documents, summarizes portfolios, and drafts client communications using Retrieval-Augmented Generation (RAG) and LangGraph agentic workflows.

Built with an emphasis on data security, modularity, and comprehensive audit logging.

---

## 🏗️ Tech Stack

- **Backend:** Python, FastAPI, LangChain, LangGraph
- **Database & Vector Store:** PostgreSQL + pgvector (Dockerized)
- **LLM & Embeddings:** Local Ollama (`llama3.1`, `nomic-embed-text`) via the Mac native app for Metal GPU acceleration. Designed for easy swap to OpenAI (`gpt-4o-mini`, `text-embedding-3-small`) or any other provider.
- **Frontend:** React (Vite, TypeScript, Tailwind CSS)
- **ORM:** SQLAlchemy 2.0 (async / asyncpg)
- **Migrations:** Alembic (async-compatible)
- **Containers:** Docker · Docker Compose

---

## 🔒 Security First: Environment Setup

**DO NOT commit your `.env` file to version control.** All configuration, database credentials, and API keys must be externalized.

**1. Copy the example environment file:**

```bash
cp .env.example .env
```

**2. Edit `.env` and set at minimum:**

| Variable | Description |
|---|---|
| `POSTGRES_PASSWORD` | Strong password for the local DB |
| `SECRET_KEY` | JWT signing key — generate with `openssl rand -hex 32` |
| `LLM_PROVIDER` | `ollama` (default, local) or `openai` |
| `OPENAI_API_KEY` | Required only when `LLM_PROVIDER=openai` |

`.env` is listed in `.gitignore`. Never override this.

---

## 🚀 Quick Start

### Option A — Ollama via Mac Native App (recommended for Apple Silicon)

Running Ollama natively gives you full Metal GPU acceleration with zero Docker overhead.

```bash
# 1. Install the Ollama Mac app from https://ollama.com
#    It runs as a background service on http://localhost:11434

# 2. Pull the required models
ollama pull llama3.1
ollama pull nomic-embed-text

# 3. In .env, point the backend at your local Ollama
#    OLLAMA_BASE_URL=http://host.docker.internal:11434
#    LLM_PROVIDER=ollama

# 4. Start only the DB + backend + frontend (no Ollama container)
docker compose up --build
```

### Option B — Fully Containerised Ollama (Linux / CI)

```bash
# Starts DB, backend, frontend, AND an Ollama container
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up --build

# Pull models inside the container (first run only)
docker exec fin_advisor_ollama ollama pull llama3.1
docker exec fin_advisor_ollama ollama pull nomic-embed-text
```

> **GPU passthrough (NVIDIA):** Uncomment the `deploy.resources` block in
> `docker-compose.ollama.yml`.

### Option C — OpenAI

```bash
# In .env:
#   LLM_PROVIDER=openai
#   OPENAI_API_KEY=sk-...
#   EMBEDDING_DIMENSIONS=1536   # text-embedding-3-small

docker compose up --build
```

### Run the database migrations

```bash
# After containers are up:
docker exec fin_advisor_backend alembic upgrade head
```

### Verify

```
GET  http://localhost:8000/health   → { "status": "ok", "llm_provider": "..." }
GET  http://localhost:8000/docs     → Swagger UI (all API routes)
GET  http://localhost:3000          → React frontend
```

---

## 📁 Project Structure

```
fin-advisor-rag/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app factory, CORS, /health
│   │   ├── api/routes/
│   │   │   ├── documents.py         # POST /upload, GET, DELETE
│   │   │   ├── chat.py              # POST /chat  (LangGraph pipeline)
│   │   │   ├── reports.py           # (planned)
│   │   │   └── audit.py             # (planned)
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic Settings (all env vars)
│   │   │   └── security.py          # JWT helpers (planned)
│   │   ├── llm/
│   │   │   ├── base.py              # LLMProvider abstract base class
│   │   │   ├── ollama_provider.py   # ChatOllama + OllamaEmbeddings
│   │   │   ├── openai_provider.py   # ChatOpenAI + OpenAIEmbeddings
│   │   │   └── factory.py           # get_llm_provider() singleton
│   │   ├── rag/
│   │   │   ├── parsing/             # structure-aware parsers (PDF/CSV/XLSX/DOCX/text)
│   │   │   │   ├── pdf.py           # text + table extraction, OCR fallback
│   │   │   │   ├── tabular.py       # row-aware CSV / XLSX → Markdown tables
│   │   │   │   ├── docx.py          # Word paragraphs, headings, tables
│   │   │   │   ├── text.py          # encoding-detecting txt/md/html/json
│   │   │   │   ├── tables.py        # Markdown table rendering helpers
│   │   │   │   └── cleaning.py      # de-hyphenation, header/footer stripping
│   │   │   ├── ingestion.py         # parsed elements → table-aware chunked LCDocuments
│   │   │   ├── embeddings.py        # embed_and_store() batched upsert
│   │   │   ├── retriever.py         # pgvector cosine similarity search
│   │   │   └── pipeline.py          # retrieve_context() + format_context()
│   │   ├── agent/
│   │   │   ├── prompts.py           # System prompts + guardrails
│   │   │   ├── tools.py             # retrieve_financial_docs, draft_client_email
│   │   │   └── graph.py             # LangGraph StateGraph (agent→retrieve→generate)
│   │   ├── db/
│   │   │   ├── models.py            # Document, DocumentChunk, AuditLog
│   │   │   └── session.py           # async engine + get_db() dependency
│   │   └── services/
│   │       ├── document_service.py  # upload_document() pipeline orchestrator
│   │       ├── audit_service.py     # log_audit_entry()
│   │       └── report_service.py    # (planned)
│   ├── migrations/                  # Alembic (async env.py, initial schema)
│   ├── tests/
│   ├── Dockerfile
│   ├── alembic.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx                  # Sidebar + main layout
│   │   ├── types/index.ts           # Shared TypeScript interfaces
│   │   ├── services/api.ts          # Axios instance + chatApi, documentsApi
│   │   ├── store/useStore.ts        # Zustand store (messages, documents)
│   │   └── components/
│   │       ├── ChatInterface/       # Chat.tsx, MessageBubble.tsx, TypingIndicator.tsx
│   │       ├── DocumentUpload/      # Uploader.tsx (drag-and-drop, scoped retrieval)
│   │       └── AuditLog/            # AuditLog.tsx
│   ├── index.html
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   ├── nginx.conf                   # SPA routing + asset caching
│   └── Dockerfile                   # Multi-stage: node build → nginx serve
├── docker-compose.yml               # db + backend + frontend
├── docker-compose.ollama.yml        # optional Ollama sidecar overlay
├── .env.example
└── README.md
```

---

## 🔄 Agent Pipeline

Every chat message flows through a three-node LangGraph state machine:

```
User query
    │
    ▼
┌─────────┐   LLM decides: call retrieve_financial_docs?
│  agent  │ ──── YES ──────────────────► ┌──────────┐
└─────────┘                              │ retrieve │  pgvector cosine search
    │                                    └────┬─────┘
    │ NO (direct / email draft)               │
    ▼                                         ▼
┌──────────┐ ◄───────────────────────── (join)
│ generate │  LLM with context-grounded system prompt
└────┬─────┘
     │
     ▼
  Response + AuditLog entry written to DB
```

**Guardrails baked into every prompt:**
- Answers may only reference retrieved document chunks
- No unsolicited investment recommendations
- Sources are cited by document ID / chunk index
- Gaps are acknowledged rather than hallucinated
- Every interaction is written to the immutable `audit_logs` table

---

## 🗄️ Data Model

| Table | Key columns |
|---|---|
| `documents` | `id`, `filename`, `file_hash` (SHA-256, unique), `status`, `upload_timestamp` |
| `document_chunks` | `id`, `document_id` (FK), `chunk_text`, `embedding` (pgvector `vector(1536)`) |
| `audit_logs` | `id`, `timestamp`, `user_query`, `llm_response`, `retrieved_document_ids[]`, `action_type` |

---

## ✅ Implementation Status

| Layer | Status |
|---|---|
| Project scaffold & Docker | ✅ Done |
| Pydantic Settings + env config | ✅ Done |
| FastAPI app, CORS, `/health` | ✅ Done |
| DB models (SQLAlchemy 2.0) | ✅ Done |
| Alembic async migrations | ✅ Done |
| LLM provider factory (Ollama / OpenAI) | ✅ Done |
| RAG ingestion (PDF/CSV/XLSX/DOCX/text, structure- & table-aware chunking) | ✅ Done |
| pgvector embeddings + similarity search | ✅ Done |
| LangGraph agent (agent → retrieve → generate) | ✅ Done |
| Document upload API (`/api/v1/documents`) | ✅ Done |
| Chat API (`/api/v1/chat`) | ✅ Done |
| Audit logging service | ✅ Done |
| React frontend (Chat, Upload, AuditLog) | ✅ Done |
| Reports API | 🔲 Planned |
| Authentication / JWT | 🔲 Planned |
| Per-user document scoping (full) | 🔲 Planned |
| Streaming chat responses | 🔲 Planned |
