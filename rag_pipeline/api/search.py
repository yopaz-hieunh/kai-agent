from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database import get_db
from rag_pipeline.api.schemas.search import SearchRequest, SearchResponse
from rag_pipeline.services.search_service import SearchService

router = APIRouter(prefix="/search", tags=["Search"])
search_service = SearchService()

@router.post("", response_model=SearchResponse)
async def perform_similarity_search(
    request: SearchRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Perform vector similarity search on ingested child chunks
    and return the associated parent chunks.
    """
    try:
        results = await search_service.search(
            query=request.query,
            top_k=request.top_k,
            db=db
        )
        return SearchResponse(results=results)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi khi thực hiện tìm kiếm vector: {str(e)}"
        )
