# Orka -- Multi-Agent AI Orchestration Platform

## Architecture Overview

```mermaid
graph TB
    User["User (Browser)"] -->|HTTP/WebSocket| Frontend["Frontend (React/TS)"]
    Frontend -->|REST + WS| Backend["Backend (FastAPI)"]
    Backend --> Master["Master Agent (planner)"]
    Master -->|"direct answer"| Synth["Synthesizer"]
    Master -->|delegates| Researcher["Researcher Agent"]
    Master -->|delegates| Coder["Coder Agent"]
    Researcher -->|results| Synth
    Coder -->|results| Synth
    Synth -->|draft| Reviewer["Reviewer Agent"]
    Reviewer -->|approve / minor_edit| User
    Reviewer -->|redo| Master
    Master -->|re-dispatch| Researcher
    Master -->|re-dispatch| Coder

    Researcher --> Ollama["Ollama (LLM Server)"]
    Coder --> Ollama
    Master --> Ollama
    Synth --> Ollama
    Reviewer --> Ollama

    Researcher --> SearchTool["Search (DDG/Brave)"]
    Researcher --> RAGTool["RAG (ChromaDB)"]
    Coder --> FileOps["File Read/Write"]

    Backend --> SessionMem["Session Memory (SQLite)"]
    Backend --> ChromaDB["ChromaDB (RAG)"]
```



## Orchestration Flow

This is the core decision flow for every user message:

```mermaid
flowchart TD
    UserMsg["User sends message"] --> Plan["Planner (Master model, JSON)"]
    Plan -->|direct| SynthDirect["Synthesize / direct answer"]
    Plan -->|researcher / coder / both| Dispatch["Dispatch sub-agents"]
    Dispatch --> Synth["Synthesizer (Master model)"]
    SynthDirect --> Draft["Draft answer"]
    Synth --> Draft

    Draft --> Reviewer["Reviewer (REVIEWER_MODEL)"]
    Reviewer -->|approve or minor_edit| Response["Stream final answer to user"]
    Reviewer -->|redo| RedoCheck{"Redo count < REVIEW_MAX_AGENT_REDOS?"}
    RedoCheck -->|yes| Dispatch
    RedoCheck -->|no| Merge["Reviewer picks best draft + polish"]
    Merge --> Response
```



The Master **planner** uses a single LLM call with structured JSON output to decide routing. For simple queries ("hi", "what's 2+2"), it responds directly. For anything requiring research or code, it delegates. After synthesis, the **reviewer** always grades the draft (`approve`, `minor_edit`, or `redo`). Up to `REVIEW_MAX_AGENT_REDOS` (default 3) full re-runs of dispatch + synthesize are allowed; then the reviewer merges the best draft.

---

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, WebSockets, asyncio
- **LLM Interface:** Ollama REST API (direct `httpx` async client)
- **Vector DB / RAG:** ChromaDB (self-hosted Docker container, Ollama embeddings)
- **Persistent Storage:** SQLite via aiosqlite (conversations, session memory)
- **Search:** `duckduckgo-search` library (primary), Brave Search API (fallback)
- **Frontend:** React 18, TypeScript, Vite, TailwindCSS, Zustand, WebSocket
- **Deployment:** Docker Compose

## Project Structure

```
orka/
├── docker-compose.yml
├── .env.example
├── README.md
│
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint
│   │   ├── config.py                # All config + per-agent model mapping
│   │   ├── database.py              # SQLite setup (aiosqlite)
│   │   │
│   │   ├── api/
│   │   │   ├── router.py            # API router aggregation
│   │   │   ├── chat.py              # POST /chat, WebSocket /ws/chat
│   │   │   ├── sessions.py          # CRUD for chat sessions
│   │   │   ├── documents.py         # Upload docs for RAG
│   │   │   └── settings.py          # View/update agent model config
│   │   │
│   │   ├── agents/
│   │   │   ├── base.py              # BaseAgent ABC
│   │   │   ├── master.py            # MasterAgent (orchestrator)
│   │   │   ├── researcher.py        # ResearcherAgent
│   │   │   ├── coder.py             # CoderAgent
│   │   │   └── registry.py          # AgentRegistry (lookup + factory)
│   │   │
│   │   ├── orchestration/
│   │   │   ├── planner.py           # Task decomposition (master decides routing)
│   │   │   ├── dispatcher.py        # Parallel/sequential agent dispatch
│   │   │   ├── synthesizer.py       # Master merges results into draft answer
│   │   │   └── reviewer.py          # Post-synthesis review, redo loop, merge fallback
│   │   │
│   │   ├── tools/
│   │   │   ├── base.py              # BaseTool ABC
│   │   │   ├── search.py            # DuckDuckGo + Brave search
│   │   │   ├── rag.py               # RAG query tool
│   │   │   └── file_ops.py          # Read/write/list workspace files
│   │   │
│   │   ├── memory/
│   │   │   ├── session.py           # Session conversation history + summary
│   │   │   └── manager.py           # Memory interface for agents
│   │   │
│   │   ├── rag/
│   │   │   ├── embeddings.py        # Ollama embedding wrapper
│   │   │   ├── indexer.py           # Chunk + index documents
│   │   │   └── retriever.py         # Similarity search
│   │   │
│   │   └── llm/
│   │       ├── client.py            # Async Ollama HTTP client
│   │       └── prompts.py           # System prompts per agent role
│   │
│   └── data/                        # Mounted volume for SQLite + workspace files
│
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── index.html
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/
│       │   ├── client.ts            # Fetch wrapper
│       │   └── websocket.ts         # WebSocket hook
│       ├── components/
│       │   ├── chat/                # Chat window, message bubbles
│       │   ├── sidebar/             # Session list, nav
│       │   ├── settings/            # Model config, document management
│       │   └── agent-panel/         # Live agent activity view
│       ├── stores/
│       │   └── chatStore.ts         # Zustand state
│       ├── hooks/
│       │   └── useChat.ts           # Chat + streaming logic
│       └── types/
│           └── index.ts
│
└── docs/
    └── architecture.md
```

---

## Phase 1: Foundation (Infrastructure + LLM Client)

### 1.1 Docker Compose

`docker-compose.yml` with three services:

- **backend** -- Python FastAPI (port 8000)
- **frontend** -- React/Vite dev server (port 3000)
- **chromadb** -- ChromaDB vector store (port 8100)

Ollama runs externally on the host at `http://127.0.0.1:11434/`. Containers reach it via `extra_hosts: ["host.docker.internal:host-gateway"]` and `OLLAMA_BASE_URL=http://host.docker.internal:11434`.

### 1.2 Configuration

`backend/app/config.py` -- Pydantic Settings, all values overridable via `.env`:

```python
class Settings(BaseSettings):
    OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"

    # Per-agent model -- swap by changing env vars, no code changes
    MASTER_MODEL: str = "qwen2.5:7b"
    RESEARCHER_MODEL: str = "qwen2.5:7b"
    CODER_MODEL: str = "qwen2.5:7b"
    REVIEWER_MODEL: str = "qwen2.5:7b"
    REVIEW_MAX_AGENT_REDOS: int = 3
    EMBEDDING_MODEL: str = "nomic-embed-text"

    # Future agents (uncomment when ready)
    # REASONER_MODEL: str = "qwen2.5:7b"

    BRAVE_API_KEY: str = ""
    SEARCH_PROVIDER: str = "duckduckgo"  # or "brave"

    CHROMADB_HOST: str = "chromadb"
    CHROMADB_PORT: int = 8100
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 50
    RAG_TOP_K: int = 5

    DATABASE_PATH: str = "data/orka.db"

    # Safety limits
    AGENT_MAX_ITERATIONS: int = 10       # max ReAct loop iterations per agent call
    AGENT_MAX_TOOL_CALLS: int = 8        # max total tool invocations per agent call
    AGENT_TIMEOUT_SECONDS: int = 3600    # hard timeout per agent execution (.env often overrides)
    PLANNER_MAX_RETRIES: int = 3         # JSON parse retries for planner output
    LLM_REQUEST_TIMEOUT: int = 900       # per-LLM-call httpx read timeout in seconds

    # Session memory
    SESSION_CONTEXT_LAST_N: int = 20     # always send last N messages verbatim
    SUMMARY_REGEN_INTERVAL: int = 10     # re-summarize every N new messages
```

### 1.3 Ollama LLM Client

`backend/app/llm/client.py` -- Thin async wrapper using `httpx`:

- `chat(model, messages, tools?, stream?)` -- chat completions, returns async generator when streaming
- `embed(model, text)` -- generate embeddings
- Connection pooling, retry with backoff, configurable timeout
- All agents use this single client instance

### 1.4 SQLite Database

`backend/app/database.py`:

- Uses `aiosqlite` for async access
- Tables: `sessions`, `messages`, `documents`
- Schema created on app startup

---

## Phase 2: Agent Framework

### 2.1 Base Agent

`backend/app/agents/base.py`:

```python
class BaseAgent(ABC):
    name: str
    role: str
    model: str
    system_prompt: str
    tools: list[BaseTool]

    async def run(self, task: str, context: AgentContext) -> AgentResponse:
        # ReAct loop with safety limits:
        # 1. Build messages: system prompt + session context + task
        # 2. Call LLM (with tool definitions if agent has tools)
        # 3. If LLM requests a tool call:
        #      - check tool_call_count < AGENT_MAX_TOOL_CALLS
        #      - execute tool, append result, loop back to step 2
        # 4. If LLM returns text -> return as final response
        # 5. If iteration_count >= AGENT_MAX_ITERATIONS -> force stop,
        #      return whatever the agent has so far with a warning
        #
        # Entire run() wrapped in asyncio.wait_for(timeout=AGENT_TIMEOUT_SECONDS)
```

The ReAct loop is the core pattern: the LLM reasons about what to do, optionally calls a tool, observes the result, and repeats until it has a final answer.

**Safety limits** (all configurable via `.env`):

- **Max iterations** (`AGENT_MAX_ITERATIONS=10`): caps the reason-act loop. If hit, the agent returns its best partial answer with a warning appended.
- **Max tool calls** (`AGENT_MAX_TOOL_CALLS=8`): prevents tool spam. Once exhausted, the agent is told "no more tool calls available, provide your final answer now" and the LLM is called one last time without tool definitions.
- **Timeout** (`AGENT_TIMEOUT_SECONDS`, default 3600): hard wall-clock timeout via `asyncio.wait_for()` around the agent loop. If hit, the agent returns a timeout message.
- **Per-LLM-call timeout** (`LLM_REQUEST_TIMEOUT`, default 900): httpx read timeout for each Ollama request; must stay **below** `AGENT_TIMEOUT_SECONDS` so one slow `/api/chat` is not cut off by the agent cap first.

### 2.2 Three Initial Agents

**MasterAgent** (`master.py`):

- Orchestrator role -- never called by other agents
- Analyzes user intent, decides routing (direct answer / researcher / coder / both)
- Synthesizes final answer from delegated results
- Tools: none (it delegates, doesn't do tool work itself)

**ResearcherAgent** (`researcher.py`):

- Gathers information from web search and RAG
- Tools: Search, RAG
- System prompt emphasizes: cite sources, be thorough, distinguish facts from speculation

**CoderAgent** (`coder.py`):

- Generates code, explains code, suggests fixes
- Tools: FileOps (read/write/list files in workspace)
- System prompt emphasizes: provide complete working code, explain changes, follow best practices
- Does NOT execute code -- it reads existing files, understands them, and provides code suggestions / writes code to files

### 2.3 Agent Registry

`backend/app/agents/registry.py`:

- Dict mapping role string to agent class + config
- `get_agent(role: str) -> BaseAgent` factory method
- New agents added by registering class + adding model env var to config

---

## Phase 3: Tools

### 3.1 Tool Base Class

```python
class BaseTool(ABC):
    name: str
    description: str
    parameters: dict  # JSON Schema

    async def execute(self, **kwargs) -> ToolResult:
        ...

    def to_ollama_tool(self) -> dict:
        """Convert to Ollama's tool/function format for the API call."""
```

### 3.2 Search Tool

`backend/app/tools/search.py`:

- `web_search(query, max_results=5)` -- search the web
- Primary: `duckduckgo-search` library (free, no key)
- Fallback: Brave Search API when DDG fails or is rate-limited
- Returns list of `{title, url, snippet}`
- Auto-fallback: tries DDG first, catches errors, falls back to Brave if `BRAVE_API_KEY` is set

### 3.3 File Operations

`backend/app/tools/file_ops.py`:

- `read_file(path)` -- read file contents
- `write_file(path, content)` -- write/overwrite file
- `list_directory(path)` -- list files and folders
- All paths scoped to a configurable workspace directory (prevents escape)
- The Coder agent uses this to read existing code and write code suggestions

### 3.4 RAG Query Tool

`backend/app/tools/rag.py`:

- `query_documents(query, top_k=5)` -- semantic search over indexed documents
- Returns relevant chunks with source file and relevance score

---

## Phase 4: Session Memory

### 4.1 Conversation History

`backend/app/memory/session.py`:

- All messages stored in SQLite `messages` table (role, content, session_id, timestamp, metadata)
- Full history always persisted -- nothing is ever deleted from the DB
- Context window managed via a **sliding window + summary** strategy (see below)

### 4.2 Context Window Strategy

The key challenge: local 7B models have limited context windows (~8K-32K tokens), but conversations can grow indefinitely. The strategy uses three tiers:

```
Context sent to agent = [system prompt] + [summary of older messages] + [last N messages]
```

- **Last N messages** (`SESSION_CONTEXT_LAST_N=20`): the most recent 20 messages are always sent in full. This preserves exact wording, code blocks, and nuance from the recent conversation. Configurable via env var.
- **Summary of older messages**: when the conversation exceeds N messages, everything before the last N is summarized into a condensed block. The summary is regenerated periodically (every 10 new messages) via an LLM call: "Summarize the key facts, decisions, and context from this conversation."
- **Summary caching**: the summary is stored in the `sessions` table (`context_summary` column) so it doesn't need to be regenerated on every request. Only regenerated when new messages push old ones past the window.

This ensures:

- Recent context is never lost (last N messages verbatim)
- Important older context is preserved (summary captures key facts)
- Token budget stays bounded regardless of conversation length

### 4.3 Memory Manager

`backend/app/memory/manager.py`:

- `get_context(session_id) -> list[Message]` -- returns summary (as a system-role message) + last N messages
- `save_message(session_id, role, content)` -- persist message, trigger re-summarization if needed
- `get_full_history(session_id)` -- returns all messages (for UI display, not for LLM context)
- Builds the context block injected into every agent call
- Future: will add long-term memory retrieval here (ChromaDB-backed user preferences)

---

## Phase 5: RAG Pipeline

### 5.1 Embeddings

`backend/app/rag/embeddings.py`:

- Uses Ollama's `nomic-embed-text` model (self-hosted, no external API)
- `embed_text(text) -> list[float]`
- `embed_batch(texts) -> list[list[float]]`

### 5.2 Document Indexing

`backend/app/rag/indexer.py`:

- Accepts uploaded files (PDF, TXT, MD, source code)
- Splits into chunks using recursive character text splitter (512 chars, 50 overlap)
- Generates embeddings for each chunk
- Stores in ChromaDB collection with metadata (filename, chunk_index, timestamp)

### 5.3 Retrieval

`backend/app/rag/retriever.py`:

- `retrieve(query, top_k=5) -> list[Chunk]`
- Embeds query, runs ChromaDB similarity search
- Returns chunks with content, source file, and distance score

---

## Phase 6: Orchestration

### 6.1 Planner

`backend/app/orchestration/planner.py`:

- Master Agent decides routing via LLM call that outputs JSON
- Input: user message + session context
- Output: structured JSON decision validated against a Pydantic model:

```python
class PlanDecision(BaseModel):
    action: Literal["direct", "researcher", "coder", "researcher_and_coder"]
    direct_response: str | None = None
    researcher_task: str | None = None
    coder_task: str | None = None
    needs_review: bool = False

class PlannerOutput(BaseModel):
    decision: PlanDecision
```

**JSON parsing with fallback** (critical for reliability with local models):

1. **Attempt 1**: Call LLM with system prompt instructing JSON-only output. Parse response with `PlannerOutput.model_validate_json()`.
2. **Attempt 2** (if parse fails): Extract JSON from the response using regex (`\{.*\}` greedy match across the text, since models often wrap JSON in markdown or explanatory text). Parse extracted JSON.
3. **Attempt 3** (if still fails): Re-prompt the LLM with the original response appended and an explicit correction: "Your previous response was not valid JSON. Respond with ONLY the JSON object, no other text." Parse again.
4. **Final fallback** (after `PLANNER_MAX_RETRIES=3` total failures): Default to `action=direct` and have the Master Agent answer the query directly in a plain text LLM call. This guarantees the user always gets a response, even if structured planning fails.

Each retry is logged so we can monitor JSON reliability per model and tune prompts.

Routing logic:

- Simple/conversational queries: `action=direct`, master responds immediately
- Research questions: `action=researcher`, dispatches to researcher
- Code requests: `action=coder`, dispatches to coder
- Complex tasks needing both: `action=researcher_and_coder`, runs both in parallel

### 6.2 Dispatcher

`backend/app/orchestration/dispatcher.py`:

- Executes the plan from the planner
- Independent agents run concurrently via `asyncio.gather()`
- Streams progress events (agent_start, tool_call, agent_done) to frontend via WebSocket callback
- Per-agent timeout to prevent hanging

### 6.3 Synthesizer

`backend/app/orchestration/synthesizer.py`:

- After agent results are collected, Master model synthesizes a **draft** answer
- Single LLM call: "Given these results from the team, produce the final response"
- If only one agent was called: may pass through directly or lightly edit (skipped when `review_feedback` is set for a redo)
- If multiple agents: merges research findings with code into coherent response
- On reviewer **redo**, `review_feedback` is prepended so the next draft addresses the critique

### 6.4 Reviewer

`backend/app/orchestration/reviewer.py` — `produce_answer_with_review()`:

- Runs after every synthesis (not gated on planner `needs_review`)
- Uses `REVIEWER_MODEL` (default `qwen2.5:7b`) with JSON-only prompts (`REVIEWER_VERDICT_PROMPT`, `REVIEWER_MERGE_PROMPT`)
- **Verdicts:**
  - `approve` — send draft (or reviewer’s `final_answer` if provided)
  - `minor_edit` — reviewer returns full polished `final_answer`
  - `redo` — re-run `dispatch()` + `synthesize()` with `redo_feedback` injected
- **Redo cap:** `REVIEW_MAX_AGENT_REDOS` (default 3) extra full cycles after the first
- **Fallback:** `pick_best_and_polish()` — all drafts sent to reviewer; returns `chosen_index` + merged `final_answer`
- WebSocket: `agent_start` / `agent_done` with `agent: "reviewer"` (no tool loop; not a `BaseAgent` subclass)
- Entry point: `app/api/chat.py` calls `produce_answer_with_review()` instead of separate dispatch + synthesize

---

## Phase 7: API Layer

### 7.1 REST Endpoints

- `POST /api/chat` -- send message, returns full response (non-streaming fallback)
- `GET /api/sessions` -- list all sessions
- `POST /api/sessions` -- create new session
- `GET /api/sessions/{id}` -- get session with message history
- `DELETE /api/sessions/{id}` -- delete session
- `POST /api/documents` -- upload document for RAG indexing
- `GET /api/documents` -- list indexed documents
- `DELETE /api/documents/{id}` -- remove document from index
- `GET /api/settings/agents` -- get agent model assignments
- `PUT /api/settings/agents` -- update model assignments

### 7.2 WebSocket Streaming

`WS /ws/chat/{session_id}` -- real-time streaming:

```json
{"type": "status", "data": {"message": "Planning..."}}
{"type": "agent_start", "data": {"agent": "researcher", "task": "..."}}
{"type": "tool_call", "data": {"agent": "researcher", "tool": "web_search", "input": "..."}}
{"type": "tool_result", "data": {"agent": "researcher", "tool": "web_search", "result": "..."}}
{"type": "agent_done", "data": {"agent": "researcher", "response": "..."}}
{"type": "agent_start", "data": {"agent": "reviewer", "task": "Reviewing draft answer"}}
{"type": "agent_done", "data": {"agent": "reviewer", "response": "[approve] ..."}}
{"type": "token", "data": {"content": "partial text..."}}
{"type": "final_answer", "data": {"content": "full answer", "sources": []}}
{"type": "error", "data": {"message": "..."}}
```

The frontend uses these events to show real-time agent activity and stream the final answer token-by-token.

---

## Phase 8: Frontend (React/TypeScript)

### 8.1 Layout

- **Sidebar** (left): session list, new chat, settings link
- **Chat area** (center): message thread with streaming, markdown rendering, code highlighting
- **Agent panel** (collapsible, right or bottom): shows agent activity in real-time -- which agent is working, tool calls, intermediate results

### 8.2 Key Components

- `ChatWindow` -- scrollable message list, auto-scroll on new content
- `MessageBubble` -- renders markdown (react-markdown), code blocks with syntax highlighting (highlight.js/prism)
- `MessageInput` -- textarea with send button, file upload for RAG
- `AgentActivityPanel` -- timeline/accordion showing agent work steps
- `SessionList` -- sidebar with session history, search
- `SettingsPanel` -- model assignment per agent, document management

### 8.3 State

Zustand with slices:

- `chatSlice` -- current session, messages, streaming state, input draft
- `agentSlice` -- active agents, their progress, tool calls
- `settingsSlice` -- agent configs, document list

### 8.4 Styling

TailwindCSS, dark-mode-first. Clean interface inspired by modern chat UIs with the addition of the agent activity transparency panel.

---

## Future Enhancements (Post v1)

These are deferred from v1 but the architecture supports them:

- **Reasoner Agent** -- deep analysis, chain-of-thought for complex logic problems (routed sub-agent like researcher/coder)
- **Long-term Memory** -- ChromaDB-backed user preferences, learned patterns across sessions
- **Code Executor** -- sandboxed execution of generated code with output capture
- **Democratic Voting** -- multiple agents independently solve, then vote on best answer
- **More Search Providers** -- SearXNG, Tavily, Serper
- **Multi-user Support** -- authentication, per-user memory and sessions

---

## Implementation Order

1. **Phase 1** -- Infrastructure: Docker Compose + config + Ollama client + SQLite
2. **Phase 2** -- Agents: BaseAgent, Master, Researcher, Coder, Registry
3. **Phase 3** -- Tools: Search, FileOps, RAG query
4. **Phase 4** -- Memory: Session history + summarization
5. **Phase 5** -- RAG: Embeddings, indexing, retrieval
6. **Phase 6** -- Orchestration: Planner, dispatcher, synthesizer, reviewer
7. **Phase 7** -- API: REST + WebSocket endpoints
8. **Phase 8** -- Frontend: React UI

Each phase is built and tested before moving to the next. A basic end-to-end flow (user sends message -> master -> direct answer -> response) should work after phases 1-2 + 6-7, allowing incremental feature addition.