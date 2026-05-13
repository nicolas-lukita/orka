from __future__ import annotations

import logging

from app.memory.session import (
    get_messages,
    get_message_count,
    get_context_summary,
    save_context_summary,
    get_summary_message_count,
    save_message,
)
from app.config import settings
from app.llm.client import ollama_client

logger = logging.getLogger(__name__)

SUMMARY_PROMPT = """Summarize the following conversation into key facts, decisions, preferences, and important context.
Be concise but preserve all critical information. Use bullet points.

Conversation:
{conversation}

Summary:"""


async def get_context(session_id: str) -> tuple[str, list[dict]]:
    """Returns (context_summary, recent_messages) for agent consumption.

    Uses sliding window + summary strategy:
    - Last N messages sent verbatim
    - Everything older summarized into a condensed block
    """
    total = await get_message_count(session_id)
    last_n = settings.SESSION_CONTEXT_LAST_N

    if total <= last_n:
        messages = await get_messages(session_id)
        return "", messages

    summary = await get_context_summary(session_id)
    summary_msg_count = await get_summary_message_count(session_id)
    messages_since_summary = total - summary_msg_count

    if not summary or messages_since_summary >= settings.SUMMARY_REGEN_INTERVAL + last_n:
        summary = await _regenerate_summary(session_id, total, last_n)

    recent = await get_messages(session_id, limit=last_n)
    return summary, recent


async def add_message(session_id: str, role: str, content: str, metadata: dict | None = None):
    await save_message(session_id, role, content, metadata)


async def get_full_history(session_id: str) -> list[dict]:
    return await get_messages(session_id)


async def _regenerate_summary(session_id: str, total: int, last_n: int) -> str:
    all_messages = await get_messages(session_id)
    older_messages = all_messages[:-last_n] if last_n < len(all_messages) else []

    if not older_messages:
        return ""

    conversation_text = "\n".join(
        f"{m['role'].upper()}: {m['content'][:500]}" for m in older_messages
    )

    existing_summary = await get_context_summary(session_id)
    if existing_summary:
        conversation_text = f"Previous summary:\n{existing_summary}\n\nNew messages:\n{conversation_text}"

    try:
        response = await ollama_client.chat(
            model=settings.MASTER_MODEL,
            messages=[
                {"role": "user", "content": SUMMARY_PROMPT.format(conversation=conversation_text)},
            ],
            stream=False,
        )
        summary = response.get("message", {}).get("content", "")
        await save_context_summary(session_id, summary, total)
        logger.info("Regenerated summary for session %s (%d messages)", session_id, total)
        return summary
    except Exception as e:
        logger.error("Failed to regenerate summary: %s", e)
        return existing_summary if existing_summary else ""
