from __future__ import annotations

import uuid
import logging
from typing import BinaryIO

import chromadb

from app.rag.embeddings import embed_batch
from app.config import settings

logger = logging.getLogger(__name__)

_chroma_client: chromadb.HttpClient | None = None
COLLECTION_NAME = "orka_documents"


def _get_chroma() -> chromadb.HttpClient:
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.HttpClient(
            host=settings.CHROMADB_HOST,
            port=settings.CHROMADB_PORT,
        )
    return _chroma_client


def _get_collection():
    return _get_chroma().get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def _chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]

    separators = ["\n\n", "\n", ". ", " "]
    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        if end < len(text):
            best_split = end
            for sep in separators:
                idx = text.rfind(sep, start, end)
                if idx > start:
                    best_split = idx + len(sep)
                    break
            end = best_split

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        start = end - overlap if end < len(text) else len(text)

    return chunks


async def index_document(
    doc_id: str,
    filename: str,
    content: str,
) -> int:
    chunks = _chunk_text(content, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)

    if not chunks:
        return 0

    batch_size = 32
    total_indexed = 0

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i:i + batch_size]
        embeddings = await embed_batch(batch)

        ids = [f"{doc_id}_chunk_{i + j}" for j in range(len(batch))]
        metadatas = [
            {
                "document_id": doc_id,
                "filename": filename,
                "chunk_index": i + j,
                "total_chunks": len(chunks),
            }
            for j in range(len(batch))
        ]

        collection = _get_collection()
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=batch,
            metadatas=metadatas,
        )
        total_indexed += len(batch)

    logger.info("Indexed %d chunks from %s", total_indexed, filename)
    return total_indexed


async def delete_document(doc_id: str):
    collection = _get_collection()
    try:
        collection.delete(where={"document_id": doc_id})
        logger.info("Deleted document %s from index", doc_id)
    except Exception as e:
        logger.error("Failed to delete document %s: %s", doc_id, e)


def read_file_content(file: BinaryIO, filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext == "pdf":
        try:
            import fitz  # PyMuPDF
            pdf = fitz.open(stream=file.read(), filetype="pdf")
            text = "\n\n".join(page.get_text() for page in pdf)
            pdf.close()
            return text
        except ImportError:
            return file.read().decode("utf-8", errors="replace")

    return file.read().decode("utf-8", errors="replace")
