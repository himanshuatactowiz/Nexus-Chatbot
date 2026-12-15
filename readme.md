# Nexus Chatbot

Self-hosted AI assistant for business analytics dashboards. Uses a locally hosted LLM via **Ollama**, **FastAPI** backend, **MongoDB** read-only aggregation queries, **local RAG** over application documentation, **React** chat UI, and date-wise structured logging.

---

## Tech Stack

- **Backend**: Python, FastAPI, Uvicorn, PyMongo, HTTPX, NumPy
- **AI / Embeddings**: Local Ollama (`qwen3` for chat, `nomic-embed-text` for embeddings)
- **Database**: MongoDB (read-only aggregation pipelines with validation)
- **Frontend**: React + Vite (`frontend/`)
- **Testing**: Pytest (`tests/`)

---

## Project Structure

```text
nexus_chatbot/
├── app/
│   ├── main.py                  # FastAPI entrypoint
│   ├── api/
│   │   ├── dependencies.py
│   │   └── routes/              # /health, /chat, /conversations
│   ├── core/                    # config, security (X-User-Id), logging
│   ├── llm/                     # Ollama client, prompts, model manager
│   ├── orchestration/           # request router & orchestration agent
│   ├── database/                # MongoDB connection, schema, validator, generator
│   ├── rag/                     # document loader, chunker, embeddings, retriever
│   ├── memory/                  # per-user conversation history & summarizer
│   ├── analytics/               # table/metrics reports & chart generator
│   ├── models/                  # Pydantic request/response schemas
│   └── services/                # ChatService wiring
├── frontend/                    # React + Vite dashboard chat UI
├── scripts/
│   └── dev.mjs                  # Runs backend + frontend together
├── tests/                       # Pytest unit & API tests
├── data/documents/              # Place .md, .txt, .json docs here for RAG
├── logs/                        # Daily app_YYYY-MM-DD.log & chats_YYYY-MM-DD.jsonl
├── main.py                      # Terminal CLI chatbot
├── package.json                 # Root scripts (dev, test, build)
├── requirements.txt             # Python dependencies
├── .env.example                 # Environment variable template
└── .gitignore
```

---

## Configuration

Copy `.env.example` to `.env` and update values as needed:

```env
APP_NAME="Nexus Chatbot"
APP_ENV=development
LOG_LEVEL=INFO

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
OLLAMA_TIMEOUT=120

MONGODB_URI=mongodb://localhost:27017/ACT-Nexus2
MONGODB_DB_NAME=ACT-Nexus2
```

---

## Setup & Running

### 1. Install Dependencies

```powershell
# Python dependencies
.\venv\Scripts\pip.exe install -r requirements.txt

# React frontend dependencies
npm --prefix frontend install
```

### 2. Run Backend + Frontend Together

```powershell
npm run dev
```

- **FastAPI Backend**: `http://127.0.0.1:8000` (Swagger docs at `/docs`)
- **React Frontend**: `http://localhost:5173` (or the Vite URL shown in terminal)

### 3. Run Separately (Optional)

```powershell
# Backend only
.\venv\Scripts\uvicorn.exe app.main:app --reload

# Frontend only
npm --prefix frontend run dev

# Terminal CLI chatbot
.\venv\Scripts\python.exe main.py
```

### 4. Run Tests & Frontend Build

```powershell
npm test
npm run build
```

### 5. Backup & Restore MongoDB (Windows → Mac)

Uses `MONGODB_URI` and `MONGODB_DB_NAME` from `.env`:

```powershell
# On Windows (current network) — dumps collections to data/db_backup/
npm run db:backup

# Copy data/db_backup/ to your Mac, set .env to the Mac MongoDB URL, then run:
npm run db:restore
```

---

## API Endpoints

All endpoints except `/health` require the `X-User-Id` header for per-user conversation isolation.

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Service, Ollama, MongoDB, and RAG index status |
| `POST` | `/chat` | Send `{ message, conversation_id?, include_chart?, chart_type? }` |
| `GET` | `/conversations` | List conversations for the current user |
| `GET` | `/conversations/{id}` | Get conversation messages and summary |
| `DELETE` | `/conversations/{id}` | Delete a user's conversation |

---

## Using with Any MongoDB Database

The database, schema, query, and analytics layers are schema-agnostic:

1. Update `MONGODB_URI` and `MONGODB_DB_NAME` in `.env`.
2. *(Optional)* Pass `allowed_collections` to `SchemaManager` / `QueryValidator` in `app/services/chat_service.py` to limit exposed collections.
3. *(Optional)* Update domain nouns in `DATABASE_KEYWORDS` or enable `use_llm_fallback=True` in `app/orchestration/router.py`.
4. Replace docs in `data/documents/` and clear `chroma_db/vectors.json` before re-indexing.

---

## Logs

Daily logs are written automatically to `logs/` (git-ignored):

- `logs/app_YYYY-MM-DD.log` — application and HTTP logs with timestamps.
- `logs/chats_YYYY-MM-DD.jsonl` — structured JSON trace per chat turn (`timestamp`, `request_id`, `user_id`, `conversation_id`, `question`, `category`, `status`, `duration_ms`, `steps`, `answer`).
