from pathlib import Path
from typing import List
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from auth import get_current_user
from config import get_settings
from database import get_db
from models import Document, User
from schemas import ChunkPreview, DocumentType, DocumentOut
from services.document_processor import chunk_pages_with_metadata, extract_document_pages
from services.vector_store import vector_store

router = APIRouter(prefix="/api/documents", tags=["Documents"])
settings = get_settings()

ALLOWED_EXTENSIONS = {".pdf", ".txt"}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


@router.get("", response_model=List[DocumentOut])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )
    return [DocumentOut.model_validate(d) for d in docs]


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    document_type: DocumentType = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    safe_name = Path(file.filename).name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Only PDF and TXT files are allowed.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds 20 MB size limit.")

    student_dir = Path(settings.UPLOAD_DIR) / f"student_{current_user.id}"
    student_dir.mkdir(parents=True, exist_ok=True)
    stored_path = student_dir / f"{uuid.uuid4().hex[:8]}_{safe_name}"
    stored_path.write_bytes(content)

    doc_row = Document(
        user_id=current_user.id,
        filename=safe_name,
        document_type=document_type,
        processing_status="processing",
        file_path=str(stored_path),
    )
    db.add(doc_row)
    db.commit()
    db.refresh(doc_row)

    try:
        pages = extract_document_pages(stored_path)
        if not pages:
            raise ValueError("No readable text could be extracted from the document.")

        chunks = chunk_pages_with_metadata(
            pages=pages,
            student_id=current_user.id,
            filename=safe_name,
            document_type=document_type,
            document_id=doc_row.id,
        )
        if not chunks:
            raise ValueError("Document yielded zero text chunks after processing.")

        vector_store.add_chunks(chunks)
        doc_row.page_count = len(pages)
        doc_row.chunk_count = len(chunks)
        doc_row.processing_status = "completed"
        doc_row.error_message = None
    except Exception as exc:
        doc_row.processing_status = "failed"
        doc_row.error_message = str(exc)

    db.commit()
    db.refresh(doc_row)
    return DocumentOut.model_validate(doc_row)


@router.get("/{document_id}/chunks", response_model=List[ChunkPreview])
def get_document_chunks(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    all_chunks = vector_store.get_student_chunks(student_id=current_user.id)
    doc_chunks = [c for c in all_chunks if c["document_id"] == doc.id]
    return [ChunkPreview(**c) for c in doc_chunks[:30]]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    vector_store.delete_document_chunks(current_user.id, doc.id)
    if doc.file_path:
        try:
            Path(doc.file_path).unlink(missing_ok=True)
        except Exception:
            pass
    db.delete(doc)
    db.commit()
    return None
