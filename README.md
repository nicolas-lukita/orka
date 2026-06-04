# Orka

Self-hosted multi-agent AI orchestration platform. Multiple specialized AI agents collaborate to provide the best possible answers -- powered by Ollama and local LLMs.

## Architecture

```
User → Master Agent → decides routing:
  ├─ Direct answer (simple queries)
  ├─ Researcher Agent (web search, RAG)
  ├─ Coder Agent (code generation, file ops)
  └─ Both (parallel execution)
→ Collect results → Master synthesizes draft answer
→ Reviewer Agent grades the draft:
  ├─ approve         → send as-is
  ├─ minor_edit      → reviewer polishes and sends
  └─ redo            → re-run sub-agents with feedback
                       (up to REVIEW_MAX_AGENT_REDOS = 3 extra runs;
                        then reviewer picks the best draft and tweaks it)
→ Final answer
```

**Stack:** Python/FastAPI backend, React/TypeScript frontend, Ollama LLM inference, ChromaDB for RAG, SQLite for persistence.

## Documentation

- **[Backend overview](docs/backend-overview.md)** — what the server does, how it fits together, how to run it
- **[Adding sub-agents](docs/adding-subagents.md)** — extend planner + dispatcher with new roles

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- [Ollama](https://ollama.ai/) running on the host machine

Pull the required models:

```bash
ollama pull qwen2.5:7b
ollama pull qwen2.5-coder:7b
ollama pull nomic-embed-text
```

# Quick Start

## 1. Clone and configure:

```bash
cp .env.example .env
# Edit .env if needed (defaults work out of the box)
```

## 2. Configure Ollama connection

Orka supports both macOS and Linux, but Docker networking behaves differently between them.

### macOS / Docker Desktop

No additional setup required.

Use the default `.env`:

```env
OLLAMA_BASE_URL=http://host.docker.internal:11434
```

Run normally:

```bash
docker compose up --build
```

---

### Linux

Linux containers cannot automatically access host services through `host.docker.internal` the same way Docker Desktop does.

The recommended Linux setup is:

- Run Ollama directly on the host
- Run the backend container in `host` networking mode
- Connect to Ollama through `localhost`

---

### Linux setup steps

#### 1. Make Ollama listen outside localhost

Create a systemd override:

```bash
sudo systemctl edit ollama
```

Add:

```ini
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
```

Then reload and restart:

```bash
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

Verify:

```bash
ss -tulpn | grep 11434
```

You should see:

```text
0.0.0.0:11434
```

Test:

```bash
curl http://localhost:11434
```

Expected response:

```text
Ollama is running
```

---

#### 2. Create a Linux-specific Docker Compose override

Create `docker-compose.linux.yml`:

```yaml
services:
  backend:
    network_mode: host

  frontend:
    extra_hosts:
      - "host.docker.internal:host-gateway"
    environment:
      - VITE_DEV_BACKEND_ORIGIN=http://host.docker.internal:8000
```

---

#### 3. Update `.env`

For Linux:

```env
OLLAMA_BASE_URL=http://localhost:11434
```

Why `localhost`?

Because `network_mode: host` makes the backend container share the host network namespace directly.

---

#### 4. Start services

```bash
docker compose -f docker-compose.yml -f docker-compose.linux.yml up --build
```

## 3. Open the UI

Frontend:

```text
http://localhost:3000
```

Backend API:

```text
http://localhost:8000
```

Health check:

```text
http://localhost:8000/health
```

## Configuration

All settings are in `.env`. **Pydantic loads `.env` over `app/config.py` defaults** — if you still see old timeouts in errors, your `.env` is overriding the code defaults.

Key options:

| Variable           | Default                             | Description                                |
| ------------------ | ----------------------------------- | ------------------------------------------ |
| `OLLAMA_BASE_URL`  | `http://host.docker.internal:11434` | Ollama server URL                          |
| `MASTER_MODEL`     | `qwen2.5:7b`                        | Model for the master/orchestrator agent    |
| `RESEARCHER_MODEL` | `qwen2.5:7b`                        | Model for the researcher agent             |
| `CODER_MODEL`      | `qwen2.5-coder:7b`                  | Model for the coder agent                  |
| `REVIEWER_MODEL`   | `qwen2.5:7b`                        | Model for the reviewer / final-check agent |
| `EMBEDDING_MODEL`  | `nomic-embed-text`                  | Model for RAG embeddings                   |
| `SEARCH_PROVIDER`  | `duckduckgo`                        | Search provider (`duckduckgo` or `brave`)  |
| `BRAVE_API_KEY`    | (empty)                             | Brave Search API key (optional fallback)   |

To swap a model, just change the env var and restart -- no code changes needed.

### Safety Limits

| Variable                 | Default | Description                                                                                                                                                                      |
| ------------------------ | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `AGENT_MAX_ITERATIONS`   | `10`    | Max ReAct loop iterations per agent                                                                                                                                              |
| `AGENT_MAX_TOOL_CALLS`   | `8`     | Max tool invocations per agent call                                                                                                                                              |
| `AGENT_TIMEOUT_SECONDS`  | `3600`  | Hard wall-clock timeout per agent run in seconds (1h default; keep **>** `LLM_REQUEST_TIMEOUT`)                                                                                  |
| `LLM_REQUEST_TIMEOUT`    | `900`   | httpx read timeout per Ollama request in seconds (15m default; raise in `.env` if needed)                                                                                        |
| `REVIEW_MAX_AGENT_REDOS` | `3`     | Max reviewer-requested full re-runs of sub-agents after the first synthesis. After this limit the reviewer picks the best draft and polishes it instead of running another redo. |

## Features

- **Multi-agent orchestration** -- Master agent analyzes queries and delegates to specialized agents
- **Reviewer-gated answers** -- Reviewer agent grades every draft (`approve` / `minor_edit` / `redo`), can polish small issues itself, and forces up to 3 sub-agent redos before merging the best draft as a fallback
- **Web search** -- DuckDuckGo (free) with Brave Search API fallback
- **RAG** -- Upload documents, they're chunked, embedded, and searchable
- **Session memory** -- Sliding window + summary strategy keeps context across long conversations
- **Code assistance** -- Coder agent reads/writes files and provides code suggestions
- **Real-time UI** -- WebSocket streaming shows agent activity (including the reviewer) as it happens
- **Configurable models** -- Swap any agent's model via environment variables

## Development

Run backend and frontend separately for development:

### Backend

```bash
cd backend

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

uvicorn app.main:app --reload --port 8000
```

### Frontend

Requires Node.js 20+.

```bash
cd frontend

npm install
npm run dev
```

---

## API

| Method            | Path                    | Description                  |
| ----------------- | ----------------------- | ---------------------------- |
| `POST`            | `/api/chat`             | Send message (non-streaming) |
| `WS`              | `/ws/chat/{session_id}` | Streaming chat via WebSocket |
| `GET/POST/DELETE` | `/api/sessions`         | Session CRUD                 |
| `POST/GET/DELETE` | `/api/documents`        | Document management (RAG)    |
| `GET/PUT`         | `/api/settings/agents`  | Agent model configuration    |

---

# Troubleshooting

## Ollama connection errors

Example:

```text
ConnectError | All connection attempts failed
```

Common causes:

- Ollama is not running
- Wrong `OLLAMA_BASE_URL`
- Linux host networking not configured
- Ollama still bound to `127.0.0.1`
- Using Linux without the override compose file

Verify Ollama:

```bash
curl http://localhost:11434
```

Verify models:

```bash
curl http://localhost:11434/api/tags
```

---

## Frontend proxy errors

Example:

```text
http proxy error
getaddrinfo ENOTFOUND backend
```

Usually caused by:

- Using `network_mode: host` while frontend still points to `backend`
- Incorrect `VITE_DEV_BACKEND_ORIGIN`
- Missing `extra_hosts` entry on Linux

Linux override should use:

```yaml
frontend:
  extra_hosts:
    - "host.docker.internal:host-gateway"
  environment:
    - VITE_DEV_BACKEND_ORIGIN=http://host.docker.internal:8000
```

---
