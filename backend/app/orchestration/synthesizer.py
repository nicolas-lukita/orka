from __future__ import annotations

import logging

from app.llm.client import ollama_client
from app.llm.prompts import MASTER_SYNTHESIZER_PROMPT, MASTER_SYSTEM_PROMPT
from app.agents.base import AgentContext
from app.config import settings
from app.orchestration.dispatcher import DispatchResult
from app.orchestration.planner import PlanDecision

logger = logging.getLogger(__name__)


async def synthesize(
    user_message: str,
    decision: PlanDecision,
    dispatch_result: DispatchResult,
    context: AgentContext,
    review_feedback: str | None = None,
) -> str:
    if decision.action == "direct":
        if decision.direct_response:
            if review_feedback:
                return await _direct_answer(user_message, context, review_feedback=review_feedback)
            return decision.direct_response
        return await _direct_answer(user_message, context, review_feedback=review_feedback)

    use_single_agent_shortcut = (
        not review_feedback
        and len(dispatch_result.agent_responses) == 1
    )
    if use_single_agent_shortcut:
        _, resp = next(iter(dispatch_result.agent_responses.items()))
        if not resp.timed_out and not resp.hit_limit:
            return resp.content

    agent_results_text = _format_agent_results(dispatch_result)

    if not agent_results_text.strip():
        return await _direct_answer(user_message, context, review_feedback=review_feedback)

    prompt = MASTER_SYNTHESIZER_PROMPT.format(agent_results=agent_results_text)
    if review_feedback:
        prompt = (
            "The previous draft was rejected in review. Address the following feedback "
            "when producing the final answer (still do not mention internal review or agents):\n"
            f"{review_feedback}\n\n"
            f"{prompt}"
        )

    messages = [{"role": "system", "content": MASTER_SYSTEM_PROMPT}]

    if context.context_summary:
        messages.append({
            "role": "system",
            "content": f"Conversation context:\n{context.context_summary}",
        })

    for msg in context.conversation_history:
        messages.append({"role": msg["role"], "content": msg["content"]})

    messages.append({"role": "user", "content": user_message})
    messages.append({"role": "system", "content": prompt})

    try:
        response = await ollama_client.chat(
            model=settings.MASTER_MODEL,
            messages=messages,
            stream=False,
        )
        return response.get("message", {}).get("content", "I apologize, but I couldn't generate a response.")
    except Exception as e:
        logger.error("Synthesizer failed: %s", e)
        parts = []
        for name, resp in dispatch_result.agent_responses.items():
            parts.append(f"**{name.title()} findings:**\n{resp.content}")
        return "\n\n".join(parts) if parts else "I apologize, but I encountered an error generating the response."


async def _direct_answer(
    user_message: str,
    context: AgentContext,
    review_feedback: str | None = None,
) -> str:
    messages = [{"role": "system", "content": MASTER_SYSTEM_PROMPT}]

    if context.context_summary:
        messages.append({
            "role": "system",
            "content": f"Conversation context:\n{context.context_summary}",
        })

    for msg in context.conversation_history:
        messages.append({"role": msg["role"], "content": msg["content"]})

    user_content = user_message
    if review_feedback:
        user_content = (
            f"{user_message}\n\n"
            "[Reviewer feedback — improve your answer accordingly; do not mention this block to the user:]\n"
            f"{review_feedback}"
        )
    messages.append({"role": "user", "content": user_content})

    response = await ollama_client.chat(
        model=settings.MASTER_MODEL,
        messages=messages,
        stream=False,
    )
    return response.get("message", {}).get("content", "")


def _format_agent_results(dispatch_result: DispatchResult) -> str:
    parts = []

    for name, resp in dispatch_result.agent_responses.items():
        header = f"=== {name.upper()} AGENT RESULTS ==="
        warnings = []
        if resp.timed_out:
            warnings.append("[TIMED OUT - partial results]")
        if resp.hit_limit:
            warnings.append("[HIT ITERATION LIMIT - may be incomplete]")

        warning_text = " ".join(warnings)
        parts.append(f"{header}\n{warning_text}\n{resp.content}")

    for name, error in dispatch_result.errors.items():
        parts.append(f"=== {name.upper()} AGENT ERROR ===\n{error}")

    return "\n\n".join(parts)
