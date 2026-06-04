import logging

from pydantic import model_validator
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"

    MASTER_MODEL: str = "qwen2.5:7b"
    RESEARCHER_MODEL: str = "qwen2.5:7b"
    CODER_MODEL: str = "qwen2.5:7b"
    REVIEWER_MODEL: str = "qwen2.5:7b"
    # Max times the reviewer may ask to re-run sub-agents after the first synthesis.
    REVIEW_MAX_AGENT_REDOS: int = 3
    EMBEDDING_MODEL: str = "nomic-embed-text"

    BRAVE_API_KEY: str = ""
    SEARCH_PROVIDER: str = "duckduckgo"

    CHROMADB_HOST: str = "chromadb"
    CHROMADB_PORT: int = 8100
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 50
    RAG_TOP_K: int = 5

    DATABASE_PATH: str = "data/orka.db"

    AGENT_MAX_ITERATIONS: int = 10
    AGENT_MAX_TOOL_CALLS: int = 8
    # Whole agent loop (many LLM + tool steps); keep well above LLM_REQUEST_TIMEOUT.
    AGENT_TIMEOUT_SECONDS: int = 3600
    PLANNER_MAX_RETRIES: int = 3
    # Per-request read timeout to Ollama (first token + full body for one /api/chat call).
    LLM_REQUEST_TIMEOUT: int = 900

    SESSION_CONTEXT_LAST_N: int = 20
    SUMMARY_REGEN_INTERVAL: int = 10

    WORKSPACE_DIR: str = "data/workspace"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @model_validator(mode="after")
    def log_timeout_misconfiguration(self) -> "Settings":
        if self.AGENT_TIMEOUT_SECONDS < self.LLM_REQUEST_TIMEOUT:
            logger.warning(
                "AGENT_TIMEOUT_SECONDS (%s) < LLM_REQUEST_TIMEOUT (%s): a single slow "
                "/api/chat can hit the agent asyncio timeout before httpx read timeout. "
                "Set AGENT_TIMEOUT_SECONDS higher than LLM_REQUEST_TIMEOUT (defaults are aligned).",
                self.AGENT_TIMEOUT_SECONDS,
                self.LLM_REQUEST_TIMEOUT,
            )
        return self

    def get_agent_model(self, role: str) -> str:
        model_map = {
            "master": self.MASTER_MODEL,
            "researcher": self.RESEARCHER_MODEL,
            "coder": self.CODER_MODEL,
            "reviewer": self.REVIEWER_MODEL,
        }
        return model_map.get(role, self.MASTER_MODEL)


settings = Settings()
