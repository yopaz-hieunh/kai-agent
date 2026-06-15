from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status as http_status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
from typing import List, Optional

from shared.database import get_db
from rag_pipeline.models import KnowledgeStatus, SourceType
from rag_pipeline.api.schemas.knowledge import (
    KnowledgeResponse, KnowledgeDetailResponse, KnowledgeListResponse,
    ProcessingStatusResponse, URLCreateRequest, FAQCreateRequest, ArticleCreateRequest,
    FAQUpdateRequest, ArticleUpdateRequest, URLUpdateRequest, ParentChunkResponse
)

from rag_pipeline.services.knowledge_service import KnowledgeService

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])
knowledge_service = KnowledgeService()

@router.post("/file/upload", response_model=KnowledgeResponse, status_code=http_status.HTTP_201_CREATED)
async def upload_file_knowledge(
    file: UploadFile = File(...),
    company_id: Optional[UUID] = None,
    created_by: Optional[UUID] = None,
    process_mode: Optional[str] = Form("default"),
    db: AsyncSession = Depends(get_db)
):
    """Upload a document file to the Knowledge Base."""
    try:
        knowledge = await knowledge_service.upload_file(
            file=file,
            company_id=company_id,
            created_by=created_by,
            db=db,
            process_mode=process_mode
        )
        return knowledge

    except ValueError as e:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi tải file: {str(e)}")

@router.post("/url", response_model=KnowledgeResponse, status_code=http_status.HTTP_201_CREATED)
async def create_url_knowledge(
    request: URLCreateRequest,
    db: AsyncSession = Depends(get_db)
):
    """Add a web URL to the Knowledge Base (scraped using Firecrawl)."""
    try:
        knowledge = await knowledge_service.create_url(
            url=request.url,
            update_frequency=request.update_frequency,
            company_id=request.company_id,
            db=db
        )
        return knowledge
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.post("/faq", response_model=KnowledgeResponse, status_code=http_status.HTTP_201_CREATED)
async def create_faq_knowledge(
    request: FAQCreateRequest,
    db: AsyncSession = Depends(get_db)
):
    """Add a Q&A Pair (FAQ) to the Knowledge Base."""
    try:
        knowledge = await knowledge_service.create_faq(
            question=request.question,
            answer=request.answer,
            company_id=request.company_id,
            db=db
        )
        return knowledge
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.post("/article", response_model=KnowledgeResponse, status_code=http_status.HTTP_201_CREATED)
async def create_article_knowledge(
    request: ArticleCreateRequest,
    db: AsyncSession = Depends(get_db)
):
    """Add a direct text article to the Knowledge Base."""
    try:
        knowledge = await knowledge_service.create_article(
            title=request.title,
            content=request.content,
            company_id=request.company_id,
            db=db
        )
        return knowledge
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.get("", response_model=KnowledgeListResponse)
async def list_knowledges(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    source_type: Optional[SourceType] = None,
    status: Optional[KnowledgeStatus] = None,
    db: AsyncSession = Depends(get_db)
):
    """List all active knowledges in the database with optional filtering."""
    try:
        items, total = await knowledge_service.list_knowledges(
            db=db,
            limit=limit,
            offset=offset,
            source_type=source_type,
            status=status
        )
        return KnowledgeListResponse(
            items=items,
            total=total,
            limit=limit,
            offset=offset
        )
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.get("/{id}", response_model=KnowledgeDetailResponse)
async def get_knowledge_details(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get detailed information about a knowledge record, including source details and chunk counts."""
    details = await knowledge_service.get_knowledge_details(id, db)
    if not details:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tri thức")
    return details

@router.get("/{id}/status", response_model=ProcessingStatusResponse)
async def get_knowledge_status(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Check processing status and progress of a knowledge record (for UI polling)."""
    details = await knowledge_service.get_knowledge_details(id, db)
    if not details:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tri thức")
    return details["knowledge"]

@router.delete("/{id}", status_code=http_status.HTTP_204_NO_CONTENT)
async def delete_knowledge(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Soft delete a knowledge record and its corresponding source metadata. Chunks are hard deleted."""
    try:
        await knowledge_service.delete_knowledge(id, db)
    except ValueError as e:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi xóa: {str(e)}")

@router.post("/{id}/reprocess", response_model=KnowledgeResponse)
async def reprocess_knowledge(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Re-trigger background processing task for a knowledge record."""
    try:
        return await knowledge_service.reprocess_knowledge(id, db)
    except ValueError as e:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.put("/faq/{id}", response_model=KnowledgeResponse)
async def update_faq_knowledge(
    id: UUID,
    request: FAQUpdateRequest,
    db: AsyncSession = Depends(get_db)
):
    """Update FAQ question/answer details and trigger background reprocessing."""
    try:
        return await knowledge_service.update_faq(faq_id=id, question=request.question, answer=request.answer, db=db)
    except ValueError as e:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.put("/article/{id}", response_model=KnowledgeResponse)
async def update_article_knowledge(
    id: UUID,
    request: ArticleUpdateRequest,
    db: AsyncSession = Depends(get_db)
):
    """Update Article content and title, triggering background reprocessing."""
    try:
        return await knowledge_service.update_article(article_id=id, title=request.title, content=request.content, db=db)
    except ValueError as e:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.put("/url/{id}", response_model=KnowledgeResponse)
async def update_url_knowledge(
    id: UUID,
    request: URLUpdateRequest,
    db: AsyncSession = Depends(get_db)
):
    """Update Web URL details and trigger background reprocessing."""
    try:
        return await knowledge_service.update_url(url_id=id, url=request.url, update_frequency=request.update_frequency, db=db)
    except ValueError as e:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{id}/chunks", response_model=List[ParentChunkResponse])
async def get_knowledge_chunks(
    id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve parent and child chunks for a knowledge record (without embeddings)."""
    try:
        chunks = await knowledge_service.get_knowledge_chunks(id, db)
        return chunks
    except Exception as e:
        raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

