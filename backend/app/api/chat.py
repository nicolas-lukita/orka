from __future__ import annotations

import asyncio
import uuid
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.agents.base import AgentContext
from app.memory.manager import get_context, add_message
from app.orchestration.planner import plan
from app.orchestration.dispatcher import dispatch
from app.orchestration.synthesizer import synthesize
from app.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


@router.post("/api/chat")
async def chat_endpoint(req: ChatRequest):
    session_id = req.session_id or await _ensure_session(None)
    context_summary, recent_messages = await get_context(session_id)

    await add_message(session_id, "user", req.message)

    context = AgentContext(
        session_id=session_id,
        conversation_history=recent_messages,
        context_summary=context_summary,
    )

    decision = await plan(req.message, context_summary, recent_messages)
    dispatch_result = await dispatch(decision, context)
    answer = await synthesize(req.message, decision, dispatch_result, context)

    await add_message(session_id, "assistant", answer)
    await _auto_title(session_id, req.message)

    return {
        "session_id": session_id,
        "message": answer,
        "decision": decision.action,
        "agents_used": list(dispatch_result.agent_responses.keys()),
    }


@router.websocket("/ws/chat/{session_id}")
async def ws_chat(websocket: WebSocket, session_id: str):
    await websocket.accept()

    session_id = await _ensure_session(session_id)

    try:
        while True:
            data = await websocket.receive_text()
            try:
                payload = json.loads(data)
                user_message = payload.get("message", "")
            except json.JSONDecodeError:
                user_message = data

            if not user_message.strip():
                continue

            # Parallel agents share this callback; concurrent send_text can reorder frames.
            ws_send_lock = asyncio.Lock()

            async def locked_send(event_type: str, data: dict) -> None:
                async with ws_send_lock:
                    await _send_event(websocket, event_type, data)

            await locked_send("status", {"message": "Processing..."})

            context_summary, recent_messages = await get_context(session_id)
            await add_message(session_id, "user", user_message)

            context = AgentContext(
                session_id=session_id,
                conversation_history=recent_messages,
                context_summary=context_summary,
            )

            async def event_callback(event: dict):
                await locked_send(event["type"], event.get("data", {}))

            await locked_send("status", {"message": "Planning..."})
            decision = await plan(user_message, context_summary, recent_messages)
            await locked_send("planning", {
                "action": decision.action,
                "researcher_task": decision.researcher_task,
                "coder_task": decision.coder_task,
            })

            dispatch_result = await dispatch(decision, context, event_callback)

            await locked_send("status", {"message": "Synthesizing answer..."})
            answer = await synthesize(user_message, decision, dispatch_result, context)

            await add_message(session_id, "assistant", answer)
            await _auto_title(session_id, user_message)

            await locked_send("final_answer", {
                "content": answer,
                "session_id": session_id,
                "decision": decision.action,
                "agents_used": list(dispatch_result.agent_responses.keys()),
            })

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected for session %s", session_id)
    except Exception as e:
        logger.error("WebSocket error: %s", e)
        try:
            await _send_event(websocket, "error", {"message": str(e)})
        except Exception:
            pass


async def _send_event(websocket: WebSocket, event_type: str, data: dict):
    await websocket.send_text(json.dumps({"type": event_type, "data": data}))


async def _ensure_session(session_id: str | None) -> str:
    db = await get_db()
    try:
        if session_id:
            cursor = await db.execute("SELECT id FROM sessions WHERE id = ?", (session_id,))
            if await cursor.fetchone():
                return session_id

        new_id = session_id or str(uuid.uuid4())
        await db.execute(
            "INSERT INTO sessions (id, title) VALUES (?, ?)",
            (new_id, "New Chat"),
        )
        await db.commit()
        return new_id
    finally:
        await db.close()


async def _auto_title(session_id: str, first_message: str):
    db = await get_db()
    try:
        cursor = await db.execute("SELECT title FROM sessions WHERE id = ?", (session_id,))
        row = await cursor.fetchone()
        if row and row["title"] == "New Chat":
            title = first_message[:80].strip()
            if len(first_message) > 80:
                title += "..."
            await db.execute(
                "UPDATE sessions SET title = ? WHERE id = ?",
                (title, session_id),
            )
            await db.commit()
    finally:
        await db.close()
