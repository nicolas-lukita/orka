from app.agents.base import BaseAgent
from app.llm.prompts import MASTER_SYSTEM_PROMPT


class MasterAgent(BaseAgent):
    name = "master"
    role = "master"
    system_prompt = MASTER_SYSTEM_PROMPT
