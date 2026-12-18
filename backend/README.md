# Universal AI Agent Platform

FastAPI backend for AI chat, document Q&A, RAG, tools, and conversation history.
Groq handles chat and answers; OpenAI creates document embeddings.

## Runtime architecture

- Python 3.11+, FastAPI, Uvicorn, Pydantic Settings
- MongoDB Atlas with PyMongo 4.x
- Atlas Vector Search for document chunks (`text-embedding-3-small`, 1536 dimensions, cosine similarity)
- Groq for chat and answer generation
- OpenAI for embeddings only
- Tavily for web search
- JWT authentication and Argon2id password hashing

User, conversation, message, document, chunk, task, usage, and tool records are
stored in MongoDB. Records use UUID string identifiers; user-owned records are
scoped by their owner's ID.

## Configure MongoDB

From PowerShell:

```powershell
cd "C:\Users\vikas\Desktop\Universal AI Agent Platform\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

In `backend\.env`, set `MONGODB_URI` to the connection URI from Atlas and
`MONGODB_DATABASE=universal_ai_agent`. Keep that URI and all API keys in `.env`;
the file is excluded by `backend\.gitignore`. Do not paste credentials into
source code or commit `.env`.

Also configure `GROQ_API_KEY`, `OPENAI_API_KEY`, and `JWT_SECRET_KEY` (at least
32 characters). `TAVILY_API_KEY` is required while `WEB_SEARCH_ENABLED=true`.
Keep `LLM_PROVIDER=groq`, `EMBEDDING_PROVIDER=openai`,
`OPENAI_EMBEDDING_MODEL=text-embedding-3-small`, and
`EMBEDDING_DIMENSIONS=1536`.

### Gmail SMTP password recovery

Password recovery uses a six-digit code delivered through Gmail SMTP. In a Google
account with 2-Step Verification enabled, create an App Password and set
`SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL`. Use `smtp.gmail.com`,
port `587`, and `SMTP_USE_TLS=true`. Do not use the normal Gmail password.
Optionally set `PASSWORD_RESET_CODE_TTL_MINUTES` (default `10`). Codes are hashed
in MongoDB, expire automatically, and are invalidated after five incorrect attempts.
Resending is limited to once per `PASSWORD_RESET_RESEND_SECONDS` (default `60`).
Use `/health/smtp` to verify that credentials are configured without exposing
them, and use `/health/smtp/test` to authenticate to Gmail without sending a reset
email.

### Initialize database indexes

After confirming the Atlas URI and database name, run:

```powershell
python -m scripts.initialize_mongodb
```

The command pings MongoDB, creates the app's standard indexes, requests the
`document_chunks_vector_index` Atlas Vector Search index, and waits up to five
minutes for its status to become `READY`. It is safe to rerun. If Atlas does
not support Vector Search or the database user lacks permission, the command
fails; document RAG is not ready until that index is `READY`. The index uses
the `embedding` field with 1536 dimensions and cosine similarity, and indexes
`user_id` and `document_id` as filters.

`GET /health/db` checks the MongoDB connection with `ping`; it does not create
collections or indexes.
The phone enrollment endpoint also ensures that phone-number index exists
before accepting a verification request.

## Document Q&A

The chat composer accepts text messages only; file upload and image analysis
are disabled. Existing documents already stored in MongoDB can still be
queried through the document API.

## Run

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health
- Database health: http://localhost:8000/health/db
- Readiness: http://localhost:8000/ready

## Tests

```powershell
python -m pytest -v
```

Tests use `mongomock` and mocked provider responses. They do not access the
configured Atlas database or make paid API calls.

## Docker

`docker compose up --build` runs the backend and loads its environment from
`backend\.env`. The backend connects to the configured MongoDB URI; PostgreSQL
is not started by this Compose file.

## Existing PostgreSQL files and data

The former PostgreSQL models, Alembic migrations, and inspection scripts remain
in the repository for historical reference. They are not used by the current
application runtime. This MongoDB cutover does not run PostgreSQL migrations,
copy or delete PostgreSQL records, or change the PostgreSQL server. Do not run
the legacy Alembic commands as part of MongoDB setup.

## API groups

- `/api/v1/auth`
- `/api/v1/chat`
- `/api/v1/documents`
- `/api/v1/history`
- `/api/v1/agents`
- `/api/v1/usage`
