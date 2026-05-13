from __future__ import annotations

import logging

from app.llm.client import ollama_client
from app.config import settings

logger = logging.getLogger(__name__)


async def embed_text(text: str) -> list[float]:
    embeddings = await ollama_client.embed(text, model=settings.EMBEDDING_MODEL)
    if embeddings:
        return embeddings[0]
    raise RuntimeError("Failed to generate embedding")


async def embed_batch(texts: list[str]) -> list[list[float]]:
    embeddings = await ollama_client.embed(texts, model=settings.EMBEDDING_MODEL)
    if len(embeddings) == len(texts):
        return embeddings
    raise RuntimeError(f"Expected {len(texts)} embeddings, got {len(embeddings)}")
