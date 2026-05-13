from __future__ import annotations

import logging

from app.tools.base import BaseTool, ToolResult
from app.config import settings

logger = logging.getLogger(__name__)

_retriever = None


def set_retriever(retriever):
    global _retriever
    _retriever = retriever


class RAGQueryTool(BaseTool):
    name = "query_documents"
    description = "Search through uploaded documents using semantic similarity. Returns relevant text chunks with source information."
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query to find relevant documents",
            },
            "top_k": {
                "type": "integer",
                "description": "Number of results to return (default 5)",
            },
        },
        "required": ["query"],
    }

    async def execute(self, query: str, top_k: int | None = None, **kwargs) -> ToolResult:
        if _retriever is None:
            return ToolResult(
                content="RAG system is not initialized. No documents have been indexed.",
                success=False,
            )

        top_k = top_k or settings.RAG_TOP_K
        try:
            chunks = await _retriever.retrieve(query, top_k=top_k)
            if not chunks:
                return ToolResult(content="No relevant documents found for your query.")

            lines = []
            for i, chunk in enumerate(chunks, 1):
                lines.append(f"--- Result {i} (source: {chunk['source']}, score: {chunk['score']:.3f}) ---")
                lines.append(chunk["content"])
                lines.append("")
            return ToolResult(content="\n".join(lines))
        except Exception as e:
            logger.error("RAG query failed: %s", e)
            return ToolResult(content=f"Error querying documents: {e}", success=False)
