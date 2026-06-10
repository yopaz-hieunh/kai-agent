from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
from typing import List

from shared.database import get_db
from rag_pipeline.api.schemas.document import DocumentResponse, DocumentDetailResponse, ProcessingStatusResponse
from rag_pipeline.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["Documents"])
document_service = DocumentService()

@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """Upload a file to the RAG Pipeline."""
    try:
        doc = await document_service.upload_and_process(file, db)
        return doc
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi tải file: {str(e)}")

@router.get("", response_model=List[DocumentResponse])
async def list_documents(
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db)
):
    """List all documents in the database."""
    try:
        return await document_service.list_documents(db, limit, offset)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.get("/{id}", response_model=DocumentDetailResponse)
async def get_document_details(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get detailed information about a document including parent and child chunk counts."""
    details = await document_service.get_document_details(id, db)
    if not details:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu")
    
    doc = details["doc"]
    return DocumentDetailResponse(
        id=doc.id,
        title=doc.title,
        file_type=doc.file_type,
        file_hash=doc.file_hash,
        storage_url=doc.storage_url,
        status=doc.status,
        error_message=doc.error_message,
        metadata=doc.metadata_ or {},
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        parent_chunk_count=details["parent_chunk_count"],
        child_chunk_count=details["child_chunk_count"]
    )

@router.get("/{id}/status", response_model=ProcessingStatusResponse)
async def get_document_status(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Check processing status of a document (for UI polling)."""
    doc = await document_service.get_document_status(id, db)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu")
    return doc

@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a document and all associated chunks."""
    try:
        await document_service.delete_document(id, db)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi xóa: {str(e)}")

@router.post("/{id}/reprocess", response_model=DocumentResponse)
async def reprocess_document(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Re-trigger background processing for a failed or pending document."""
    try:
        return await document_service.reprocess_document(id, db)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(e) else status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
