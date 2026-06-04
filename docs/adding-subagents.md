# Adding sub-agents to the backend

This guide explains how specialized agents (“sub-agents”) are wired today and how to add a new one. The stack is **modular at the class/tool level**, but **orchestration is partly explicit**: the planner’s JSON schema and the dispatcher’s branches must know about each agent role you want to run.

---

## How a message becomes agent work

1. **Planner** (`app/orchestration/planner.py`) calls the master model with `MASTER_PLANNER_PROMPT`. The model must return **only JSON** matching `PlanDecision` (`action`, `direct_response`, `researcher_task`, `coder_task`, `needs_review`).
2. **Dispatcher** (`app/orchestration/dispatcher.py`) reads `decision.action`. For `researcher`, `coder`, or `researcher_and_coder` it schedules `_run_agent(...)` tasks (in parallel when two roles run).
3. **Registry** (`app/agents/registry.py`) maps a **string role** (e.g. `"researcher"`) to a `BaseAgent` subclass via `get_agent(role, tools=...)`.
4. Each agent runs `BaseAgent.run` (`app/agents/base.py`): a ReAct-style loop with Ollama tool calls. Tools are plain Python classes implementing `BaseTool` (`app/tools/base.py`).
5. **Synthesizer** (`app/orchestration/synthesizer.py`) merges agent outputs (or returns a single agent’s text when only one ran successfully).
6. **Reviewer** (`app/orchestration/reviewer.py`) grades each draft (`approve` / `minor_edit` / `redo`), may re-run dispatch + synthesize up to `REVIEW_MAX_AGENT_REDOS` times, then merges the best draft if needed. This is **not** a planner `action` and **not** a `BaseAgent` — see [Built-in reviewer](#built-in-reviewer-not-a-planner-action) below.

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

## Built-in reviewer (not a planner action)

Orka already runs a **reviewer** after every synthesized draft. It lives in orchestration only:

| Piece | Location |
|--------|-----------|
| Review loop | `app/orchestration/reviewer.py` — `produce_answer_with_review()` |
| Verdict / merge prompts | `app/llm/prompts.py` — `REVIEWER_VERDICT_PROMPT`, `REVIEWER_MERGE_PROMPT` |
| Model + redo limit | `REVIEWER_MODEL`, `REVIEW_MAX_AGENT_REDOS` in `app/config.py` |
| Settings UI | `reviewer` in `list_agents()` / `AgentModelUpdate` (no `BaseAgent` class) |

Flow: **dispatch → synthesize → reviewer JSON verdict**. On `redo`, feedback is passed into the next `synthesize()` (and direct answers when applicable); sub-agents are dispatched again. After `REVIEW_MAX_AGENT_REDOS` redos, `pick_best_and_polish()` chooses the best draft.

Do **not** add `reviewer` to `PlanDecision.action` or `dispatch()` unless you want a **second**, tool-using reviewer that runs *before* synthesis — that would be a different design from the current post-synthesis gate.

The planner field `needs_review` is legacy in the schema; the reviewer runs for **every** message today, independent of that flag.

---

## Step-by-step: add a tool-using sub-agent (example: `analyst`)

Below is the pattern for a new **ReAct** specialist the master can route to. Pick any role name; `analyst` is only an example.

### 1. Implement the agent class

Create `app/agents/analyst.py`:

```python
from app.agents.base import BaseAgent
from app.llm.prompts import ANALYST_SYSTEM_PROMPT  # add in prompts.py


class AnalystAgent(BaseAgent):
    name = "analyst"
    role = "analyst"
    system_prompt = ANALYST_SYSTEM_PROMPT
```

Add `ANALYST_SYSTEM_PROMPT` in `app/llm/prompts.py` (instructions + which tools exist, same style as `RESEARCHER_SYSTEM_PROMPT`).

### 2. Register the role

In `app/agents/registry.py`:

```python
from app.agents.analyst import AnalystAgent

_AGENT_CLASSES: dict[str, type[BaseAgent]] = {
    "master": MasterAgent,
    "researcher": ResearcherAgent,
    "coder": CoderAgent,
    "analyst": AnalystAgent,
}
```

Alternatively, without editing this dict, you can register at import time:

```python
from app.agents.registry import register_agent
from app.agents.analyst import AnalystAgent

register_agent("analyst", AnalystAgent)
```

(Ensure this runs on startup, e.g. import from `app/main.py`.)

### 3. Map a model for the role

In `app/config.py`:

- Add `ANALYST_MODEL: str = "qwen2.5:7b"` (or your default).
- Extend `get_agent_model`’s `model_map` with `"analyst": self.ANALYST_MODEL`.

In `.env` / `.env.example`:

```env
ANALYST_MODEL=qwen2.5:7b
```

If the settings UI should edit it, extend `AgentModelUpdate` and `update_agent_settings` in `app/api/settings.py`, and the frontend settings panel if you use it.

### 4. Add tools (optional)

If the analyst needs tools, implement them under `app/tools/` (see `SearchTool`, `ReadFileTool` for examples). Build a list, e.g. `_build_analyst_tools()` in `dispatcher.py`, returning only what this agent should see.

### 5. Extend the planner contract

In `app/orchestration/planner.py`, extend `PlanDecision`, for example:

```python
class PlanDecision(BaseModel):
    action: Literal[
        "direct",
        "researcher",
        "coder",
        "researcher_and_coder",
        "analyst",  # new
    ]
    ...
    analyst_task: str | None = None
```

Update `MASTER_PLANNER_PROMPT` in `app/llm/prompts.py`:

- Add `"analyst"` to the allowed `action` list in the JSON example.
- Add `"analyst_task"` to the example object.
- Add decision guidelines for when to pick `analyst`.

Update the **retry user message** in `plan()` that lists required fields so it includes `analyst_task`.

### 6. Dispatch the new role

In `app/orchestration/dispatcher.py`:

- Add `_build_analyst_tools()` if needed.
- In `dispatch()`, when `decision.action` should run the analyst (alone or combined), `tasks.append(_run_agent("analyst", decision.analyst_task or "...", context, _build_analyst_tools(), event_callback))`.

For **combined** modes (e.g. researcher + analyst), follow the same pattern as `researcher_and_coder`: append multiple `_run_agent` coroutines; `asyncio.gather` runs them concurrently.

### 7. Run and verify

- Restart the API (and rebuild Docker if you do not mount `app/` as a volume).
- Send a message that should trigger the new `action` and confirm WebSocket `agent_start` / `agent_done` show the new role name.
- Check logs if the planner returns invalid JSON (prompt or schema mismatch).

The post-synthesis **reviewer** will still run on the final draft; you do not need to change `reviewer.py` for a new routed sub-agent unless you want reviewer prompts to mention that role explicitly.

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
| Post-synthesis review | Already wired — `app/orchestration/reviewer.py` (all answers) |

---

## Future improvement (optional)

A more fully **data-driven** design could store `{role: [tool_names]}` and allowed `action` values in YAML/JSON loaded at startup, reducing edits in `dispatcher.py` and `PlanDecision`. That is not implemented today; the steps above match the current codebase.
