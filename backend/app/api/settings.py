from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.agents.registry import list_agents
from app.config import settings

router = APIRouter(prefix="/api/settings", tags=["settings"])


class AgentModelUpdate(BaseModel):
    master: str | None = None
    researcher: str | None = None
    coder: str | None = None
    reviewer: str | None = None


@router.get("/agents")
async def get_agent_settings():
    return {
        "agents": list_agents(),
        "embedding_model": settings.EMBEDDING_MODEL,
        "ollama_url": settings.OLLAMA_BASE_URL,
        "search_provider": settings.SEARCH_PROVIDER,
    }


@router.put("/agents")
async def update_agent_settings(update: AgentModelUpdate):
    if update.master:
        settings.MASTER_MODEL = update.master
    if update.researcher:
        settings.RESEARCHER_MODEL = update.researcher
    if update.coder:
        settings.CODER_MODEL = update.coder
    if update.reviewer:
        settings.REVIEWER_MODEL = update.reviewer
    return {"status": "updated", "agents": list_agents()}
