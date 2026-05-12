from __future__ import annotations

import asyncio
import logging
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable

from app.config import settings
from app.llm.client import ollama_client

logger = logging.getLogger(__name__)


@dataclass
class AgentContext:
    session_id: str
    conversation_history: list[dict] = field(default_factory=list)
    context_summary: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCallRecord:
    tool_name: str
    arguments: dict
    result: str


@dataclass
class AgentResponse:
    content: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    iterations: int = 0
    timed_out: bool = False
    hit_limit: bool = False


class AgentTimeoutError(Exception):
    pass


EventCallback = Callable[[dict], Awaitable[None]]


class BaseAgent(ABC):
    name: str
    role: str
    model: str
    system_prompt: str

    def __init__(self, model: str | None = None):
        if model:
            self.model = model
        else:
            self.model = settings.get_agent_model(self.role)
        self._tools: list[Any] = []
        self._event_callback: EventCallback | None = None

    def set_tools(self, tools: list):
        self._tools = tools

    def set_event_callback(self, callback: EventCallback):
        self._event_callback = callback

    async def _emit(self, event: dict):
        if self._event_callback:
            await self._event_callback(event)

    def _build_tool_definitions(self) -> list[dict]:
        return [t.to_ollama_tool() for t in self._tools]

    def _build_messages(self, task: str, context: AgentContext) -> list[dict]:
        messages = [{"role": "system", "content": self.system_prompt}]

        if context.context_summary:
            messages.append({
                "role": "system",
                "content": f"Conversation summary so far:\n{context.context_summary}",
            })

        for msg in context.conversation_history:
            messages.append({"role": msg["role"], "content": msg["content"]})

        messages.append({"role": "user", "content": task})
        return messages

    async def run(self, task: str, context: AgentContext) -> AgentResponse:
        try:
            return await asyncio.wait_for(
                self._run_loop(task, context),
                timeout=settings.AGENT_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.warning("Agent %s timed out after %ds", self.name, settings.AGENT_TIMEOUT_SECONDS)
            return AgentResponse(
                content=f"[Agent {self.name} timed out after {settings.AGENT_TIMEOUT_SECONDS}s]",
                timed_out=True,
            )

    async def _run_loop(self, task: str, context: AgentContext) -> AgentResponse:
        messages = self._build_messages(task, context)
        tool_defs = self._build_tool_definitions() if self._tools else None
        tool_records: list[ToolCallRecord] = []
        iteration = 0
        tool_call_count = 0

        while iteration < settings.AGENT_MAX_ITERATIONS:
            iteration += 1

            current_tools = tool_defs
            if tool_call_count >= settings.AGENT_MAX_TOOL_CALLS and tool_defs:
                current_tools = None
                messages.append({
                    "role": "system",
                    "content": "You have used all available tool calls. Provide your final answer now based on the information you've gathered.",
                })

            await self._emit({
                "type": "agent_thinking",
                "data": {"agent": self.name, "iteration": iteration},
            })

            response = await ollama_client.chat(
                model=self.model,
                messages=messages,
                tools=current_tools,
                stream=False,
            )

            msg = response.get("message", {})
            content = msg.get("content", "")
            tool_calls = msg.get("tool_calls", [])

            if not tool_calls or current_tools is None:
                return AgentResponse(
                    content=content,
                    tool_calls=tool_records,
                    iterations=iteration,
                )

            messages.append(msg)

            for tc in tool_calls:
                func = tc.get("function", {})
                tool_name = func.get("name", "")
                arguments = func.get("arguments", {})

                tool_call_count += 1

                await self._emit({
                    "type": "tool_call",
                    "data": {
                        "agent": self.name,
                        "tool": tool_name,
                        "input": json.dumps(arguments)[:500],
                    },
                })

                result = await self._execute_tool(tool_name, arguments)

                tool_records.append(ToolCallRecord(
                    tool_name=tool_name,
                    arguments=arguments,
                    result=result[:2000],
                ))

                await self._emit({
                    "type": "tool_result",
                    "data": {
                        "agent": self.name,
                        "tool": tool_name,
                        "result": result[:500],
                    },
                })

                messages.append({
                    "role": "tool",
                    "content": result,
                })

        logger.warning("Agent %s hit max iterations (%d)", self.name, settings.AGENT_MAX_ITERATIONS)
        last_content = messages[-1].get("content", "") if messages else ""
        return AgentResponse(
            content=last_content + "\n\n[Warning: Agent reached maximum iterations]",
            tool_calls=tool_records,
            iterations=iteration,
            hit_limit=True,
        )

    async def _execute_tool(self, tool_name: str, arguments: dict) -> str:
        for tool in self._tools:
            if tool.name == tool_name:
                try:
                    result = await tool.execute(**arguments)
                    return result.content if hasattr(result, "content") else str(result)
                except Exception as e:
                    logger.error("Tool %s failed: %s", tool_name, e)
                    return f"Error executing tool {tool_name}: {e}"
        return f"Unknown tool: {tool_name}"
