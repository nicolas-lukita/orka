# Orka

Self-hosted multi-agent AI orchestration platform. Multiple specialized AI agents collaborate to provide the best possible answers -- powered by Ollama and local LLMs.

## Architecture

```
User → Master Agent → decides routing:
  ├─ Direct answer (simple queries)
  ├─ Researcher Agent (web search, RAG)
  ├─ Coder Agent (code generation, file ops)
  └─ Both (parallel execution)
→ Collect results → Master synthesizes final answer
```

**Stack:** Python/FastAPI backend, React/TypeScript frontend, Ollama LLM inference, ChromaDB for RAG, SQLite for persistence.

## Documentation

- **[Backend overview (for newcomers / non-Python)](docs/backend-overview-for-beginners.md)** — what the server does, how it fits together, how to run it  
- **[Adding sub-agents](docs/adding-subagents.md)** — extend planner + dispatcher with new roles  

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- [Ollama](https://ollama.ai/) running on the host machine

Pull the required models:

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

## Quick Start

1. Clone and configure:

```bash
cp .env.example .env
# Edit .env if needed (defaults work out of the box)
```

2. Start all services:

```bash
docker compose up --build
```

3. Open the UI at **http://localhost:3000**

The backend API is at http://localhost:8000 and the health check at http://localhost:8000/health.

## Configuration

All settings are in `.env`. **Pydantic loads `.env` over `app/config.py` defaults** — if you still see old timeouts in errors, your `.env` is overriding the code defaults.

Key options:

| Variable           | Default                             | Description                               |
| ------------------ | ----------------------------------- | ----------------------------------------- |
| `OLLAMA_BASE_URL`  | `http://host.docker.internal:11434` | Ollama server URL                         |
| `MASTER_MODEL`     | `qwen2.5:7b`                        | Model for the master/orchestrator agent   |
| `RESEARCHER_MODEL` | `qwen2.5:7b`                        | Model for the researcher agent            |
| `CODER_MODEL`      | `qwen2.5:7b`                        | Model for the coder agent                 |
| `EMBEDDING_MODEL`  | `nomic-embed-text`                  | Model for RAG embeddings                  |
| `SEARCH_PROVIDER`  | `duckduckgo`                        | Search provider (`duckduckgo` or `brave`) |
| `BRAVE_API_KEY`    | (empty)                             | Brave Search API key (optional fallback)  |

To swap a model, just change the env var and restart -- no code changes needed.

### Safety Limits

| Variable                | Default | Description                         |
| ----------------------- | ------- | ----------------------------------- |
| `AGENT_MAX_ITERATIONS`  | `10`    | Max ReAct loop iterations per agent |
| `AGENT_MAX_TOOL_CALLS`  | `8`     | Max tool invocations per agent call |
| `AGENT_TIMEOUT_SECONDS` | `3600`  | Hard wall-clock timeout per agent run in seconds (1h default; keep **>** `LLM_REQUEST_TIMEOUT`) |
| `LLM_REQUEST_TIMEOUT`   | `900`   | httpx read timeout per Ollama request in seconds (15m default; raise in `.env` if needed)        |

## Features

- **Multi-agent orchestration** -- Master agent analyzes queries and delegates to specialized agents
- **Web search** -- DuckDuckGo (free) with Brave Search API fallback
- **RAG** -- Upload documents, they're chunked, embedded, and searchable
- **Session memory** -- Sliding window + summary strategy keeps context across long conversations
- **Code assistance** -- Coder agent reads/writes files and provides code suggestions
- **Real-time UI** -- WebSocket streaming shows agent activity as it happens
- **Configurable models** -- Swap any agent's model via environment variables

## Development

Run backend and frontend separately for development:

```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend (node 20)
cd frontend
npm install
npm run dev
```

## API

| Method            | Path                    | Description                  |
| ----------------- | ----------------------- | ---------------------------- |
| `POST`            | `/api/chat`             | Send message (non-streaming) |
| `WS`              | `/ws/chat/{session_id}` | Streaming chat via WebSocket |
| `GET/POST/DELETE` | `/api/sessions`         | Session CRUD                 |
| `POST/GET/DELETE` | `/api/documents`        | Document management (RAG)    |
| `GET/PUT`         | `/api/settings/agents`  | Agent model configuration    |
