from __future__ import annotations

import logging

from app.rag.embeddings import embed_text
from app.rag.indexer import _get_collection
from app.config import settings

logger = logging.getLogger(__name__)


class Retriever:
    async def retrieve(self, query: str, top_k: int | None = None) -> list[dict]:
        top_k = top_k or settings.RAG_TOP_K

        try:
            query_embedding = await embed_text(query)
        except Exception as e:
            logger.error("Failed to embed query: %s", e)
            return []

        try:
            collection = _get_collection()
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as e:
            logger.error("ChromaDB query failed: %s", e)
            return []

        chunks = []
        if results and results.get("documents"):
            docs = results["documents"][0]
            metas = results["metadatas"][0] if results.get("metadatas") else [{}] * len(docs)
            dists = results["distances"][0] if results.get("distances") else [0.0] * len(docs)

            for doc, meta, dist in zip(docs, metas, dists):
                score = 1.0 - dist
                chunks.append({
                    "content": doc,
                    "source": meta.get("filename", "unknown"),
                    "score": score,
                    "metadata": meta,
                })

        return chunks


retriever = Retriever()
