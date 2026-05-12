from __future__ import annotations

import re
import json
import logging
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.llm.client import ollama_client
from app.llm.prompts import MASTER_PLANNER_PROMPT
from app.config import settings

logger = logging.getLogger(__name__)


class PlanDecision(BaseModel):
    action: Literal["direct", "researcher", "coder", "researcher_and_coder"]
    direct_response: str | None = None
    researcher_task: str | None = None
    coder_task: str | None = None
    needs_review: bool = False


def _extract_json(text: str) -> str | None:
    """Try to extract a JSON object from text that may contain markdown or explanations."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)

    match = re.search(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", text, re.DOTALL)
    if match:
        return match.group(0)

    return None


def _parse_decision(text: str) -> PlanDecision | None:
    """Parse a PlanDecision from raw LLM output, trying multiple strategies."""
    text = text.strip()

    try:
        return PlanDecision.model_validate_json(text)
    except (ValidationError, json.JSONDecodeError):
        pass

    extracted = _extract_json(text)
    if extracted:
        try:
            return PlanDecision.model_validate_json(extracted)
        except (ValidationError, json.JSONDecodeError):
            pass

        try:
            data = json.loads(extracted)
            if "decision" in data and isinstance(data["decision"], dict):
                return PlanDecision.model_validate(data["decision"])
            return PlanDecision.model_validate(data)
        except (ValidationError, json.JSONDecodeError, KeyError):
            pass

    return None


async def plan(
    user_message: str,
    context_summary: str = "",
    recent_messages: list[dict] | None = None,
) -> PlanDecision:
    messages = [{"role": "system", "content": MASTER_PLANNER_PROMPT}]

    if context_summary:
        messages.append({
            "role": "system",
            "content": f"Conversation context:\n{context_summary}",
        })

    if recent_messages:
        for msg in recent_messages[-6:]:
            messages.append({"role": msg["role"], "content": msg["content"]})

    messages.append({"role": "user", "content": user_message})

    last_response = ""
    for attempt in range(settings.PLANNER_MAX_RETRIES):
        try:
            if attempt > 0 and last_response:
                messages.append({
                    "role": "assistant",
                    "content": last_response,
                })
                messages.append({
                    "role": "user",
                    "content": (
                        "Your previous response was not valid JSON. "
                        "Respond with ONLY a JSON object, no other text. "
                        "The JSON must have these fields: action, direct_response, researcher_task, coder_task, needs_review"
                    ),
                })

            response = await ollama_client.chat(
                model=settings.MASTER_MODEL,
                messages=messages,
                stream=False,
            )
            last_response = response.get("message", {}).get("content", "")
            logger.debug("Planner attempt %d raw: %s", attempt + 1, last_response[:300])

            decision = _parse_decision(last_response)
            if decision:
                logger.info("Planner decided: %s (attempt %d)", decision.action, attempt + 1)
                return decision

            logger.warning("Planner attempt %d: failed to parse JSON", attempt + 1)
        except Exception as e:
            logger.error("Planner attempt %d error: %s", attempt + 1, e)

    logger.warning("Planner exhausted retries, falling back to direct response")
    return PlanDecision(action="direct", direct_response=None)
