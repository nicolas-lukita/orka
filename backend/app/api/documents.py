from __future__ import annotations

import uuid
from fastapi import APIRouter, HTTPException, UploadFile, File

from app.database import get_db
from app.rag.indexer import index_document, delete_document, read_file_content

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("")
async def list_documents():
    db = await get_db()
    try:
        cursor = await db.execute(
            "SELECT id, filename, file_type, chunk_count, created_at FROM documents ORDER BY created_at DESC"
        )
        rows = await cursor.fetchall()
        return [
            {
                "id": row["id"],
                "filename": row["filename"],
                "file_type": row["file_type"],
                "chunk_count": row["chunk_count"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    finally:
        await db.close()


@router.post("")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    doc_id = str(uuid.uuid4())
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else "txt"

    content = read_file_content(file.file, file.filename)
    if not content.strip():
        raise HTTPException(status_code=400, detail="File is empty or unreadable")

    chunk_count = await index_document(doc_id, file.filename, content)

    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO documents (id, filename, file_type, chunk_count) VALUES (?, ?, ?, ?)",
            (doc_id, file.filename, ext, chunk_count),
        )
        await db.commit()
    finally:
        await db.close()

    return {
        "id": doc_id,
        "filename": file.filename,
        "file_type": ext,
        "chunk_count": chunk_count,
    }


@router.delete("/{doc_id}")
async def remove_document(doc_id: str):
    db = await get_db()
    try:
        cursor = await db.execute("SELECT id FROM documents WHERE id = ?", (doc_id,))
        if not await cursor.fetchone():
            raise HTTPException(status_code=404, detail="Document not found")

        await delete_document(doc_id)
        await db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        await db.commit()
        return {"status": "deleted"}
    finally:
        await db.close()
