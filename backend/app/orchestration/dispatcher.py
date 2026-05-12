from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

import httpx

from app.agents.base import AgentContext, AgentResponse, EventCallback
from app.agents.registry import get_agent
from app.tools.search import SearchTool
from app.tools.file_ops import ReadFileTool, WriteFileTool, ListDirectoryTool
from app.tools.rag import RAGQueryTool
from app.orchestration.planner import PlanDecision

logger = logging.getLogger(__name__)


@dataclass
class DispatchResult:
    agent_responses: dict[str, AgentResponse] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def _build_researcher_tools() -> list:
    return [SearchTool(), RAGQueryTool()]


def _build_coder_tools() -> list:
    return [ReadFileTool(), WriteFileTool(), ListDirectoryTool()]


def _format_caught_exc(exc: BaseException) -> str:
    """Many built-ins (e.g. TimeoutError, TypeError) have an empty str(); still show the type."""
    if isinstance(exc, httpx.TimeoutException):
        req = getattr(exc, "request", None)
        url = str(req.url) if req is not None else "?"
        return f"{type(exc).__name__} (request url: {url})"
    name = type(exc).__name__
    body = str(exc).strip()
    if body:
        return f"{name}: {body}"
    return f"{name} (no detail message)"


async def dispatch(
    decision: PlanDecision,
    context: AgentContext,
    event_callback: EventCallback | None = None,
) -> DispatchResult:
    result = DispatchResult()

    if decision.action == "direct":
        return result

    tasks = []

    if decision.action in ("researcher", "researcher_and_coder"):
        tasks.append(_run_agent(
            "researcher",
            decision.researcher_task or "Research the user's question",
            context,
            _build_researcher_tools(),
            event_callback,
        ))

    if decision.action in ("coder", "researcher_and_coder"):
        tasks.append(_run_agent(
            "coder",
            decision.coder_task or "Help with the user's coding request",
            context,
            _build_coder_tools(),
            event_callback,
        ))

    if tasks:
        responses = await asyncio.gather(*tasks, return_exceptions=True)

        for resp in responses:
            if isinstance(resp, Exception):
                agent_name = "unknown"
                result.errors[agent_name] = str(resp)
                logger.error("Agent dispatch error: %s", resp)
            elif isinstance(resp, tuple):
                name, agent_resp = resp
                result.agent_responses[name] = agent_resp

    return result


async def _run_agent(
    role: str,
    task: str,
    context: AgentContext,
    tools: list,
    event_callback: EventCallback | None,
) -> tuple[str, AgentResponse]:
    agent = get_agent(role, tools=tools)

    if event_callback:
        agent.set_event_callback(event_callback)
        await event_callback({
            "type": "agent_start",
            "data": {"agent": role, "task": task},
        })

    try:
        response = await agent.run(task, context)
    except Exception as e:
        logger.exception("Agent %s crashed", role)
        response = AgentResponse(
            content=f"[Agent {role} error: {_format_caught_exc(e)}]",
        )

    if event_callback:
        await event_callback({
            "type": "agent_done",
            "data": {"agent": role, "response": response.content[:500]},
        })

    return role, response
