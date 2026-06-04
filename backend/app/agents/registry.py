from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.master import MasterAgent
from app.agents.researcher import ResearcherAgent
from app.agents.coder import CoderAgent
from app.config import settings


_AGENT_CLASSES: dict[str, type[BaseAgent]] = {
    "master": MasterAgent,
    "researcher": ResearcherAgent,
    "coder": CoderAgent,
}


def get_agent(role: str, tools: list | None = None) -> BaseAgent:
    cls = _AGENT_CLASSES.get(role)
    if cls is None:
        raise ValueError(f"Unknown agent role: {role}. Available: {list(_AGENT_CLASSES.keys())}")
    model = settings.get_agent_model(role)
    agent = cls(model=model)
    if tools:
        agent.set_tools(tools)
    return agent


def register_agent(role: str, cls: type[BaseAgent]):
    _AGENT_CLASSES[role] = cls


def list_agents() -> dict[str, str]:
    agents = {role: settings.get_agent_model(role) for role in _AGENT_CLASSES}
    agents["reviewer"] = settings.REVIEWER_MODEL
    return agents
