from __future__ import annotations

import json
import logging
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.agents.base import AgentContext, EventCallback
from app.config import settings
from app.llm.client import ollama_client
from app.llm.prompts import REVIEWER_MERGE_PROMPT, REVIEWER_VERDICT_PROMPT
from app.orchestration.dispatcher import DispatchResult, dispatch
from app.orchestration.planner import PlanDecision, _extract_json
from app.orchestration.synthesizer import synthesize

logger = logging.getLogger(__name__)


class ReviewVerdict(BaseModel):
    outcome: Literal["approve", "minor_edit", "redo"]
    final_answer: str | None = None
    reason: str = ""
    redo_feedback: str | None = None


class MergeResult(BaseModel):
    chosen_index: int = Field(ge=0)
    final_answer: str


def _parse_verdict(text: str) -> ReviewVerdict | None:
    text = text.strip()
    try:
        return ReviewVerdict.model_validate_json(text)
    except (ValidationError, json.JSONDecodeError):
        pass
    extracted = _extract_json(text)
    if not extracted:
        return None
    try:
        return ReviewVerdict.model_validate_json(extracted)
    except (ValidationError, json.JSONDecodeError):
        try:
            data = json.loads(extracted)
            return ReviewVerdict.model_validate(data)
        except (ValidationError, json.JSONDecodeError, TypeError):
            return None


def _parse_merge(text: str) -> MergeResult | None:
    text = text.strip()
    try:
        return MergeResult.model_validate_json(text)
    except (ValidationError, json.JSONDecodeError):
        pass
    extracted = _extract_json(text)
    if not extracted:
        return None
    try:
        return MergeResult.model_validate_json(extracted)
    except (ValidationError, json.JSONDecodeError):
        try:
            return MergeResult.model_validate(json.loads(extracted))
        except (ValidationError, json.JSONDecodeError, TypeError):
            return None


async def _reviewer_chat(system: str, user: str) -> str:
    response = await ollama_client.chat(
        model=settings.REVIEWER_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        stream=False,
    )
    return response.get("message", {}).get("content", "").strip()


async def review_draft(
    user_message: str,
    draft_answer: str,
    decision: PlanDecision,
    dispatch_result: DispatchResult,
    attempt_number: int,
    max_redos: int,
) -> ReviewVerdict:
    """Ask the reviewer model for approve / minor_edit / redo."""

    agent_bits = []
    for name, resp in dispatch_result.agent_responses.items():
        agent_bits.append(f"{name}: (excerpt) {resp.content[:1200]}")
    agents_excerpt = "\n".join(agent_bits) if agent_bits else "(no sub-agent runs; direct answer path)"

    user = f"""User request:
{user_message}

Planner action: {decision.action}
Review attempt: {attempt_number + 1} of at most {max_redos + 1} synthesized drafts before forced merge.

Sub-agent output excerpts (context only):
{agents_excerpt}

Draft answer to evaluate:
---
{draft_answer}
---

Respond with ONLY the JSON object specified in your instructions."""

    raw = await _reviewer_chat(REVIEWER_VERDICT_PROMPT, user)
    verdict = _parse_verdict(raw)
    if verdict is None:
        logger.warning("Reviewer returned unparseable verdict; approving draft. Raw (truncated): %s", raw[:400])
        return ReviewVerdict(outcome="approve", final_answer=None, reason="parse_fallback")

    if verdict.outcome in ("approve", "minor_edit"):
        if not (verdict.final_answer and verdict.final_answer.strip()):
            verdict.final_answer = draft_answer

    return verdict


async def pick_best_and_polish(
    user_message: str,
    drafts: list[str],
    context: AgentContext,
) -> str:
    """After max redos, choose the strongest draft and polish it slightly."""

    if not drafts:
        return "I apologize, but no answer could be produced."
    if len(drafts) == 1:
        return drafts[0]

    numbered = "\n\n".join(f"### Draft {i}\n{d}" for i, d in enumerate(drafts))
    hist = ""
    if context.conversation_history:
        hist = "\n".join(
            f"{m['role']}: {m['content'][:500]}"
            for m in context.conversation_history[-4:]
        )

    user = f"""User request:
{user_message}

Recent conversation (may be empty):
{hist}

Candidate drafts (same question, different runs):
{numbered}

Respond with ONLY the JSON object specified in your instructions."""

    raw = await _reviewer_chat(REVIEWER_MERGE_PROMPT, user)
    merged = _parse_merge(raw)
    if merged is None or not merged.final_answer.strip():
        logger.warning("Reviewer merge parse failed; returning longest draft. Raw (truncated): %s", raw[:400])
        return max(drafts, key=len)

    idx = merged.chosen_index
    if idx < 0 or idx >= len(drafts):
        idx = 0
    # If model picked index but final_answer is thin, prefer its final_answer if substantial
    if len(merged.final_answer.strip()) < 20:
        return drafts[idx]
    return merged.final_answer.strip()


async def produce_answer_with_review(
    user_message: str,
    decision: PlanDecision,
    context: AgentContext,
    event_callback: EventCallback | None = None,
) -> tuple[str, DispatchResult]:
    """
    Dispatch -> synthesize -> reviewer. On redo, re-run sub-agents up to REVIEW_MAX_AGENT_REDOS times,
    then merge/polish from all drafts.
    """
    max_redos = settings.REVIEW_MAX_AGENT_REDOS
    drafts: list[str] = []
    review_feedback: str | None = None
    last_dispatch: DispatchResult = DispatchResult()

    for attempt in range(max_redos + 1):
        if attempt > 0 and event_callback:
            await event_callback({
                "type": "status",
                "data": {"message": f"Reviewer requested redo ({attempt}/{max_redos}) — re-running agents..."},
            })

        last_dispatch = await dispatch(decision, context, event_callback)
        draft = await synthesize(
            user_message,
            decision,
            last_dispatch,
            context,
            review_feedback=review_feedback,
        )
        drafts.append(draft)

        if event_callback:
            await event_callback({
                "type": "agent_start",
                "data": {"agent": "reviewer", "task": "Reviewing draft answer"},
            })

        verdict = await review_draft(
            user_message,
            draft,
            decision,
            last_dispatch,
            attempt_number=attempt,
            max_redos=max_redos,
        )

        if event_callback:
            snippet = (verdict.final_answer or draft)[:500]
            await event_callback({
                "type": "agent_done",
                "data": {
                    "agent": "reviewer",
                    "response": f"[{verdict.outcome}] {snippet}",
                },
            })

        if verdict.outcome in ("approve", "minor_edit"):
            final_text = verdict.final_answer or draft
            return final_text.strip(), last_dispatch

        if verdict.outcome == "redo":
            review_feedback = (verdict.redo_feedback or verdict.reason or "").strip() or (
                "Improve completeness, accuracy, and usefulness versus the user request."
            )
            if attempt >= max_redos:
                break
            continue

    merged = await pick_best_and_polish(user_message, drafts, context)
    if event_callback:
        await event_callback({
            "type": "agent_start",
            "data": {"agent": "reviewer", "task": "Merging drafts after max redos"},
        })
        await event_callback({
            "type": "agent_done",
            "data": {"agent": "reviewer", "response": merged[:500]},
        })
    return merged.strip(), last_dispatch
