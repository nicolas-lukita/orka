from __future__ import annotations

import json
import logging

from app.database import get_db
from app.config import settings

logger = logging.getLogger(__name__)


async def save_message(session_id: str, role: str, content: str, metadata: dict | None = None):
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO messages (session_id, role, content, metadata) VALUES (?, ?, ?, ?)",
            (session_id, role, content, json.dumps(metadata or {})),
        )
        await db.execute(
            "UPDATE sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (session_id,),
        )
        await db.commit()
    finally:
        await db.close()


async def get_messages(session_id: str, limit: int | None = None) -> list[dict]:
    db = await get_db()
    try:
        if limit:
            cursor = await db.execute(
                "SELECT role, content, metadata, created_at FROM messages "
                "WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
                (session_id, limit),
            )
            rows = await cursor.fetchall()
            rows = list(reversed(rows))
        else:
            cursor = await db.execute(
                "SELECT role, content, metadata, created_at FROM messages "
                "WHERE session_id = ? ORDER BY created_at ASC",
                (session_id,),
            )
            rows = await cursor.fetchall()

        return [
            {
                "role": row["role"],
                "content": row["content"],
                "metadata": json.loads(row["metadata"]) if row["metadata"] else {},
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    finally:
        await db.close()


async def get_message_count(session_id: str) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            "SELECT COUNT(*) as cnt FROM messages WHERE session_id = ?",
            (session_id,),
        )
        row = await cursor.fetchone()
        return row["cnt"] if row else 0
    finally:
        await db.close()


async def get_context_summary(session_id: str) -> str:
    db = await get_db()
    try:
        cursor = await db.execute(
            "SELECT context_summary, summary_message_count FROM sessions WHERE id = ?",
            (session_id,),
        )
        row = await cursor.fetchone()
        if row:
            return row["context_summary"] or ""
        return ""
    finally:
        await db.close()


async def save_context_summary(session_id: str, summary: str, message_count: int):
    db = await get_db()
    try:
        await db.execute(
            "UPDATE sessions SET context_summary = ?, summary_message_count = ? WHERE id = ?",
            (summary, message_count, session_id),
        )
        await db.commit()
    finally:
        await db.close()


async def get_summary_message_count(session_id: str) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            "SELECT summary_message_count FROM sessions WHERE id = ?",
            (session_id,),
        )
        row = await cursor.fetchone()
        return row["summary_message_count"] if row else 0
    finally:
        await db.close()
