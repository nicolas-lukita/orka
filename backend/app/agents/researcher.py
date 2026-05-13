from app.agents.base import BaseAgent
from app.llm.prompts import RESEARCHER_SYSTEM_PROMPT


class ResearcherAgent(BaseAgent):
    name = "researcher"
    role = "researcher"
    system_prompt = RESEARCHER_SYSTEM_PROMPT
