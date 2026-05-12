from app.agents.base import BaseAgent
from app.llm.prompts import CODER_SYSTEM_PROMPT


class CoderAgent(BaseAgent):
    name = "coder"
    role = "coder"
    system_prompt = CODER_SYSTEM_PROMPT
