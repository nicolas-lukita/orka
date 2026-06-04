# Backend overview

This document explains **what the Orka backend is**, **how the pieces fit together**, and **how to run it**—without assuming you know Python. You can treat Python here as “the language this server is written in,” the same way a game might be written in C++: you still run and configure it without being an expert in that language.

---

## 1. What does the backend do?

- Stores **chat sessions** and **messages** in a small database (SQLite).
- Talks to **Ollama** (runs on your computer) to run large language models (LLMs).
- Runs a **multi-step AI workflow**: plan → optional specialist agents → synthesize a draft → reviewer gate → final answer (with optional redos).
- Optionally searches **uploaded documents** (RAG) using **ChromaDB**.
- Exposes **HTTP APIs** (JSON) and a **WebSocket** channel for live updates in the UI.

---

## 2. A few words about the tech

| Term            | Plain meaning                                                                                                                                                                   |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Python**      | A programming language. You don’t need to read Python files to _run_ the project if you use Docker (see below).                                                                 |
| **FastAPI**     | A library for building web APIs in Python: “when the browser asks `/api/sessions`, run this logic and return JSON.”                                                             |
| **Uvicorn**     | A **program** that actually **listens on a port** (e.g. 8000) and runs the FastAPI app. Think “web server process.”                                                             |
| **SQLite**      | A file-based database (often `data/orka.db`). Sessions and chat messages live here.                                                                                             |
| **HTTP / REST** | Normal web requests: GET, POST, DELETE… return JSON. Used for sessions, settings, uploads.                                                                                      |
| **WebSocket**   | A **long-lived connection** so the server can **push** many small updates (agent thinking, tool use) without the browser asking again and again. Used for the live chat stream. |
| **Ollama**      | A separate app that **runs models** on your machine. The backend sends it “chat this text with these tools” over HTTP.                                                          |
| **ChromaDB**    | A vector database used here to **search document chunks** similar to a question (RAG).                                                                                          |
| **Docker**      | Packages the backend (and other services) so they run the same way on different machines, with dependencies pre-installed.                                                      |

---

## 3. Big picture: what happens when someone chats?

```
Browser (frontend)
    │
    ├─ REST: create/list/delete sessions, load history, upload docs, settings
    │
    └─ WebSocket: send user message → stream events until final answer
              │
              ▼
        FastAPI backend (this repo)
              │
              ├─ Save user message (SQLite)
              ├─ Planner (LLM): choose direct / researcher / coder / both
              ├─ Loop (reviewer may repeat up to REVIEW_MAX_AGENT_REDOS times):
              │     ├─ Dispatcher: run chosen agent(s) in parallel if needed
              │     │     └─ Each agent: call Ollama, maybe call tools (search, files, RAG…)
              │     ├─ Synthesizer (LLM): merge into a draft reply
              │     └─ Reviewer (LLM): approve / minor_edit / redo
              ├─ If max redos: reviewer picks best draft and polishes
              ├─ Save assistant message (SQLite)
              └─ Send "final_answer" event to browser
```

**Important:** Ollama and ChromaDB are **not** “inside” the Python file you open first—they are **other services** the backend talks to over the network (even if that network is your own machine).

---

## 4. Folder map (`backend/`)

Think of folders as **areas of responsibility**:

| Path                 | Role                                                                                                  |
| -------------------- | ----------------------------------------------------------------------------------------------------- |
| `app/main.py`        | **Entry point**: creates the web app, wires routes, runs startup checks (database, Ollama).           |
| `app/config.py`      | **Settings**: reads environment variables (from `.env`) like model names and timeouts.                |
| `app/api/`           | **HTTP routes**: sessions, chat (including WebSocket), documents, settings.                           |
| `app/agents/`        | **Specialist AIs**: researcher, coder, etc.—each has instructions (prompts) and can use tools.        |
| `app/orchestration/` | **Brain of the workflow**: planner (decide route), dispatcher (run agents), synthesizer (draft text), reviewer (quality gate + redos). |
| `app/tools/`         | **Actions** agents can call: web search, read file, query documents, etc.                             |
| `app/memory/`        | **Context for a session**: recent messages, optional summary, saving messages.                        |
| `app/llm/`           | **Talking to Ollama**: HTTP client + long text prompts.                                               |
| `app/rag/`           | **Documents**: chunking, embeddings, retriever used by RAG tools.                                     |
| `app/database.py`    | **SQLite setup**: tables for sessions, messages, documents metadata.                                  |
| `data/`              | **Runtime data**: SQLite file, workspace files, etc. (paths depend on config).                        |

You do **not** need to open all of these to **run** the stack—this map helps when you want to **change behavior** or **debug**.

---

## 5. How configuration works (no Python required)

Most behavior is controlled by **environment variables**—key/value settings the process reads when it starts.

- In this project, values often live in a file named **`.env`** in the **repository root** (same folder as `docker-compose.yml`), not inside `backend/` only.
- **Docker Compose** is configured to pass that `.env` file into the backend container.

Typical things you might set:

- **`OLLAMA_BASE_URL`** — where Ollama listens (from inside Docker, often `http://host.docker.internal:11434`).
- **`MASTER_MODEL` / `RESEARCHER_MODEL` / `CODER_MODEL` / `REVIEWER_MODEL`** — which Ollama model names to use.
- **`REVIEW_MAX_AGENT_REDOS`** — how many times the reviewer can ask to re-run sub-agents after the first synthesis (default `3`).
- **`LLM_REQUEST_TIMEOUT` / `AGENT_TIMEOUT_SECONDS`** — how long to wait for Ollama and for a whole agent run.

If you change `.env`, **restart the backend** so it picks up new values.

---

## 6. How to run the backend

### Option A — Recommended: Docker Compose (whole stack)

From the **repo root** (where `docker-compose.yml` is):

```bash
cp .env.example .env   # first time only; then edit if needed
docker compose up --build
```

This usually starts:

- **Backend** — e.g. http://localhost:8000
- **Frontend** — e.g. http://localhost:3000
- **ChromaDB** — used internally for RAG

**Prerequisite:** **Ollama** must be running on the **host** (your Mac/PC), with models pulled (see main README).

**Health check:** open http://localhost:8000/health — you should see JSON including whether Ollama was reachable.

### Option B — Run only the backend on your machine (Python installed)

Useful for developers who want hot reload without rebuilding a container:

1. Install **Python 3.11+** and create a virtual environment (any tutorial for “Python venv” on your OS is fine).
2. From the `backend/` folder:

   ```bash
   pip install -r requirements.txt
   ```

3. Ensure `.env` is available (often copy repo root `.env` or set variables in your shell).
4. Start Uvicorn (this is what the Docker `CMD` does):

   ```bash
   cd backend
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

You still need **Ollama** (and **ChromaDB** if you use RAG features) reachable at the URLs in `.env`.

---

## 7. Main API surface (what the frontend uses)

You don’t need to memorize this; it helps when reading logs or using a tool like **curl** or **Postman**.

| Area                                  | Purpose                                                                                                        |
| ------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `/health`                             | Simple “is the server up?” + Ollama probe.                                                                     |
| `/api/sessions`                       | List/create/rename/delete chat sessions; load one session’s messages.                                          |
| `/api/chat`                           | Non-streaming chat (optional; main UI uses WebSocket).                                                         |
| **WebSocket** `/ws/chat/{session_id}` | Streaming chat: send JSON `{"message":"..."}`; receive events (`agent_start`, `tool_call`, `agent_done` for researcher/coder/**reviewer**, `final_answer`, …). |
| `/api/documents`                      | Upload/list/delete documents for RAG.                                                                          |
| `/api/settings/agents`                | Read/update which model names are used (in-memory for the running process unless you wire persistence).        |

Exact paths are defined under `backend/app/api/`—search for `@router` if you add features.

---

## 8. Data: what is stored where?

| Store                                               | What it holds                                                   |
| --------------------------------------------------- | --------------------------------------------------------------- |
| **SQLite** (`DATABASE_PATH`, default under `data/`) | Sessions, chat messages, document metadata.                     |
| **ChromaDB** (Docker service)                       | Vector index of document **chunks** for similarity search.      |
| **Workspace folder** (`WORKSPACE_DIR`)              | Files the **coder** agent can read/write (e.g. generated code). |

---

## 9. Common “it doesn’t work” checks

1. **Ollama** running on the host? Try `http://127.0.0.1:11434` in a browser or `ollama list` in a terminal.
2. **Models pulled?** e.g. `ollama pull qwen2.5:7b`
3. **From Docker**, can the backend reach Ollama? `.env` uses `host.docker.internal` on Docker Desktop; Linux setups may differ.
4. **ChromaDB healthy?** `docker compose` logs should show the chroma service up before the backend depends on it.
5. **Timeouts** in `.env` too small for slow hardware? See main README / config comments.

---

## 10. Where to go next

- **Add a new sub-agent:** [Adding sub-agents](adding-subagents.md)
- **Deeper technical detail:** `docs.md` in the repo root (longer architecture notes)
- **Frontend / proxy / Docker networking:** main `README.md`

---

## Glossary (quick)

| Word                 | Meaning here                                                                                                           |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| **API**              | A defined set of URLs + rules for how to call them.                                                                    |
| **JSON**             | A text format for structured data `{ "key": "value" }` used by APIs.                                                   |
| **Route / endpoint** | One URL + method (e.g. `GET /api/sessions`).                                                                           |
| **Session**          | One conversation thread with its own id and messages.                                                                  |
| **RAG**              | Retrieval-Augmented Generation: search your documents, then let the model answer using that text.                      |
| **Prompt**           | Long instruction text telling the model how to behave.                                                                 |
| **Tool**             | A callable action (search, read file…) the model can request; the backend runs it and returns the result to the model. |

If something in this doc is unclear, open an issue or PR with the section name—improving onboarding text helps everyone.
