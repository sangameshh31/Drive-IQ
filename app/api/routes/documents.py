from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.ai.rag import get_index, ingest_pdf
from app.config import get_settings
from app.database.db import log_event
from app.services.store import add_document, delete_all_documents, delete_document, get_document, list_documents
from app.utils.files import new_id, safe_filename

router = APIRouter(prefix="/api/documents", tags=["documents"])

MAX_PDF_MB = 20


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)) -> dict[str, Any]:
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")

    original_name = file.filename
    ext = Path(original_name).suffix.lower()
    if ext != ".pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    content = await file.read()
    size = len(content)
    if size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if size > MAX_PDF_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"PDF too large. Maximum size is {MAX_PDF_MB} MB.")

    # Basic PDF signature check
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File does not appear to be a valid PDF.")

    doc_id = new_id("doc")
    stored_name = f"{doc_id}_{safe_filename(original_name)}"
    dest = settings.manuals_dir / stored_name
    dest.write_bytes(content)

    try:
        # PDF extraction and embedding calls are synchronous and may be slow.
        # Run ingestion in the threadpool so /health remains responsive.
        result = await run_in_threadpool(
            ingest_pdf, dest, doc_id=doc_id, document_name=original_name
        )
        record = {
            "id": doc_id,
            "filename": stored_name,
            "original_name": original_name,
            "file_path": str(dest),
            "page_count": result["page_count"],
            "chunk_count": result["chunk_count"],
            "size_bytes": size,
            "status": "indexed",
            "error_message": None,
            "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        }
        add_document(record)
        log_event("document_upload", "success", f"Indexed {original_name}", meta={"doc_id": doc_id, "chunks": result["chunk_count"]})
        return {
            "ok": True,
            "document": {
                "id": doc_id,
                "original_name": original_name,
                "page_count": result["page_count"],
                "chunk_count": result["chunk_count"],
                "size_bytes": size,
                "status": "indexed",
            },
            "ingestion": result,
        }
    except Exception as e:
        # clean up file on failure
        try:
            if dest.exists():
                dest.unlink()
        except Exception:
            pass
        log_event("document_upload", "error", f"{type(e).__name__}: {e}")
        raise HTTPException(status_code=422, detail=f"Failed to ingest PDF: {e}")


@router.get("")
def list_docs():
    docs = list_documents()
    # add size in KB for convenience
    for d in docs:
        d["size_kb"] = round((d.get("size_bytes") or 0) / 1024, 1)
    index = get_index()
    return {"documents": docs, "total": len(docs), "index_size_chunks": index.size}


@router.delete("/{doc_id}")
def delete_doc(doc_id: str):
    doc = get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    # remove from index
    index = get_index()
    removed_chunks = index.remove_document(doc_id)
    index.save()

    # delete file
    file_path = Path(doc["file_path"])
    if file_path.exists():
        try:
            file_path.unlink()
        except Exception:
            pass

    delete_document(doc_id)
    log_event("document_delete", "success", f"Deleted {doc.get('original_name')}", meta={"doc_id": doc_id, "removed_chunks": removed_chunks})
    return {"ok": True, "deleted_id": doc_id, "removed_chunks": removed_chunks}


@router.post("/clear")
def clear_all_documents():
    docs = list_documents()
    index = get_index()
    index.clear()
    # delete files
    settings = get_settings()
    for d in docs:
        p = Path(d.get("file_path", ""))
        if p.exists():
            try:
                p.unlink()
            except Exception:
                pass
    delete_all_documents()
    log_event("documents_clear", "success", f"Cleared {len(docs)} documents")
    return {"ok": True, "deleted_documents": len(docs)}
