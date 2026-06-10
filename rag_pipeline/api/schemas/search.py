from pydantic import BaseModel
from uuid import UUID
from typing import Optional, List, Any, Dict

class SearchRequest(BaseModel):
    query: str
    top_k: int = 5

class SearchResult(BaseModel):
    score: float
    child_chunk_id: UUID
    child_content: str
    parent_chunk_id: UUID
    parent_content: str
    document_title: str
    document_id: UUID
    token_count: Optional[int] = None
    embedding_cost: Optional[float] = None
    metadata: Dict[str, Any] = {}

class SearchResponse(BaseModel):
    results: List[SearchResult]
