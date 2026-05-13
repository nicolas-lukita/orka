# Adding sub-agents to the backend

This guide explains how specialized agents (“sub-agents”) are wired today and how to add a new one. The stack is **modular at the class/tool level**, but **orchestration is partly explicit**: the planner’s JSON schema and the dispatcher’s branches must know about each agent role you want to run.

---

## How a message becomes agent work

1. **Planner** (`app/orchestration/planner.py`) calls the master model with `MASTER_PLANNER_PROMPT`. The model must return **only JSON** matching `PlanDecision` (`action`, `direct_response`, `researcher_task`, `coder_task`, `needs_review`).
2. **Dispatcher** (`app/orchestration/dispatcher.py`) reads `decision.action`. For `researcher`, `coder`, or `researcher_and_coder` it schedules `_run_agent(...)` tasks (in parallel when two roles run).
3. **Registry** (`app/agents/registry.py`) maps a **string role** (e.g. `"researcher"`) to a `BaseAgent` subclass via `get_agent(role, tools=...)`.
4. Each agent runs `BaseAgent.run` (`app/agents/base.py`): a ReAct-style loop with Ollama tool calls. Tools are plain Python classes implementing `BaseTool` (`app/tools/base.py`).
5. **Synthesizer** (`app/orchestration/synthesizer.py`) merges agent outputs (or returns a single agent’s text when only one ran successfully).

The **frontend** only sees WebSocket events (`agent_start`, `tool_call`, `agent_done`, `final_answer`, etc.); it does not hard-code agent names beyond displaying whatever string the backend sends.

---

## What is already modular

| Piece | Location | How to extend |
|--------|-----------|----------------|
| Agent implementation | `app/agents/*.py` | Subclass `BaseAgent`, set `name`, `role`, `system_prompt`. |
| Registration | `app/agents/registry.py` | Add to `_AGENT_CLASSES` **or** call `register_agent(role, cls)` (e.g. from `app/main.py` startup) for optional plugins. |
| Tools | `app/tools/*.py` | Subclass `BaseTool`; implement `execute` → `ToolResult`; define `name`, `description`, `parameters` for Ollama. |
| Model per role | `app/config.py` → `get_agent_model`, `.env` | Add env field + map entry for the new `role`. |
| Settings API | `app/api/settings.py` | Extend `AgentModelUpdate` and handlers if the UI should edit the new model. |

---

## What you must still wire by hand

Today these are **not** data-driven JSON lists; they are code + prompts:

1. **`PlanDecision`** — `action` is a fixed `Literal[...]` set. New routing modes require extending this model and the planner prompt.
2. **`dispatch()`** — decides which `_run_agent` calls to make and which `_build_*_tools()` list each gets.
3. **`MASTER_PLANNER_PROMPT`** — must document the new `action` values and any new task fields so the master model emits valid JSON.
4. **Planner retry hint** — the string that lists required JSON fields (`planner.py`, user message after a failed parse) should stay in sync.

The synthesizer already formats arbitrary keys in `dispatch_result.agent_responses` via `_format_agent_results`; you usually **do not** need synthesizer changes unless you want special single-agent shortcuts.

---

## Step-by-step: add a sub-agent named `reviewer`

Below is a concrete pattern. Rename `reviewer` / files as you like.

### 1. Implement the agent class

Create `app/agents/reviewer.py`:

```python
from app.agents.base import BaseAgent
from app.llm.prompts import REVIEWER_SYSTEM_PROMPT  # add in prompts.py


class ReviewerAgent(BaseAgent):
    name = "reviewer"
    role = "reviewer"
    system_prompt = REVIEWER_SYSTEM_PROMPT
```

Add `REVIEWER_SYSTEM_PROMPT` in `app/llm/prompts.py` (instructions + which tools exist, same style as `RESEARCHER_SYSTEM_PROMPT`).

### 2. Register the role

In `app/agents/registry.py`:

```python
from app.agents.reviewer import ReviewerAgent

_AGENT_CLASSES: dict[str, type[BaseAgent]] = {
    "master": MasterAgent,
    "researcher": ResearcherAgent,
    "coder": CoderAgent,
    "reviewer": ReviewerAgent,
}
```

Alternatively, without editing this dict, you can register at import time:

```python
from app.agents.registry import register_agent
from app.agents.reviewer import ReviewerAgent

register_agent("reviewer", ReviewerAgent)
```

(Ensure this runs on startup, e.g. import from `app/main.py`.)

### 3. Map a model for the role

In `app/config.py`:

- Add `REVIEWER_MODEL: str = "qwen2.5:7b"` (or your default).
- Extend `get_agent_model`’s `model_map` with `"reviewer": self.REVIEWER_MODEL`.

In `.env` / `.env.example`:

```env
REVIEWER_MODEL=qwen2.5:7b
```

If the settings UI should edit it, extend `AgentModelUpdate` and `update_agent_settings` in `app/api/settings.py`, and the frontend settings panel if you use it.

### 4. Add tools (optional)

If the reviewer needs tools, implement them under `app/tools/` (see `SearchTool`, `ReadFileTool` for examples). Build a list, e.g. `_build_reviewer_tools()` in `dispatcher.py`, returning only what this agent should see.

### 5. Extend the planner contract

In `app/orchestration/planner.py`, extend `PlanDecision`, for example:

```python
class PlanDecision(BaseModel):
    action: Literal[
        "direct",
        "researcher",
        "coder",
        "researcher_and_coder",
        "reviewer",  # new
    ]
    ...
    reviewer_task: str | None = None
```

Update `MASTER_PLANNER_PROMPT` in `app/llm/prompts.py`:

- Add `"reviewer"` to the allowed `action` list in the JSON example.
- Add `"reviewer_task"` to the example object.
- Add decision guidelines for when to pick `reviewer`.

Update the **retry user message** in `plan()` that lists required fields so it includes `reviewer_task`.

### 6. Dispatch the new role

In `app/orchestration/dispatcher.py`:

- Add `_build_reviewer_tools()` if needed.
- In `dispatch()`, when `decision.action` should run the reviewer (alone or combined), `tasks.append(_run_agent("reviewer", decision.reviewer_task or "...", context, _build_reviewer_tools(), event_callback))`.

For **combined** modes (e.g. researcher + reviewer), follow the same pattern as `researcher_and_coder`: append multiple `_run_agent` coroutines; `asyncio.gather` runs them concurrently.

### 7. Run and verify

- Restart the API (and rebuild Docker if you do not mount `app/` as a volume).
- Send a message that should trigger the new `action` and confirm WebSocket `agent_start` / `agent_done` show the new role name.
- Check logs if the planner returns invalid JSON (prompt or schema mismatch).

---

## Tools: minimal checklist

1. Subclass `BaseTool` (`app/tools/base.py`).
2. Set `name` (must match Ollama function name), `description`, `parameters` (JSON Schema object for arguments).
3. Implement `async def execute(self, **kwargs) -> ToolResult`.
4. Register the tool only in the `_build_*_tools()` for agents that should call it (principle of least privilege).

---

## Context length and “new chat fixes it”

Long threads increase **tokens** sent to the planner, synthesizer, and each agent (`conversation_history` + summary). That can slow generation or push the model into worse behavior, but it is separate from sub-agent **modularity**. If a session feels heavy, **new chat** resets messages for that session; tuning `SESSION_CONTEXT_LAST_N` / summary behavior is done in `app/config.py` and memory code (`app/memory/`).

---

## Quick reference — files to touch for a new role

| Goal | File(s) |
|------|---------|
| Agent class + prompt | `app/agents/<role>.py`, `app/llm/prompts.py` |
| Registry | `app/agents/registry.py` (or `register_agent` at startup) |
| Model env + mapping | `app/config.py`, `.env`, optionally `app/api/settings.py` |
| Routing JSON + parse | `app/orchestration/planner.py`, `MASTER_PLANNER_PROMPT` |
| Run + tools | `app/orchestration/dispatcher.py`, optional `app/tools/*.py` |
| Synthesis | Usually unchanged — `app/orchestration/synthesizer.py` |

---

## Future improvement (optional)

A more fully **data-driven** design could store `{role: [tool_names]}` and allowed `action` values in YAML/JSON loaded at startup, reducing edits in `dispatcher.py` and `PlanDecision`. That is not implemented today; the steps above match the current codebase.
