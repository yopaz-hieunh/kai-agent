from pydantic import BaseModel, ConfigDict, model_validator
from uuid import UUID
from datetime import datetime
from typing import Optional, Any, Dict, List
from rag_pipeline.models import KnowledgeStatus, SourceType

class KnowledgeCostSchema(BaseModel):
    id: UUID
    cost_type: str
    amount: float
    token_count: Optional[int] = None
    created_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

class KnowledgeBase(BaseModel):
    name: str
    source_type: SourceType
    description: Optional[str] = None
    tags: Optional[str] = None
    is_common: bool = False
    is_deleted: bool = False
    is_archived: bool = False
    storage_url: Optional[str] = None
    status: KnowledgeStatus
    error_message: Optional[str] = None
    progress: Optional[int] = 0
    company_id: Optional[UUID] = None
    folder_id: Optional[UUID] = None

class KnowledgeResponse(KnowledgeBase):
    id: UUID
    source_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

class KnowledgeDetailResponse(KnowledgeResponse):
    parent_chunk_count: int
    child_chunk_count: int
    source_detail: Optional[Dict[str, Any]] = None
    costs: List[KnowledgeCostSchema] = []

    @model_validator(mode="before")
    @classmethod
    def flatten_and_serialize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
            
        flattened = {}
        # If knowledge exists inside dict, flatten it
        if "knowledge" in data:
            k_obj = data["knowledge"]
            if hasattr(k_obj, "__table__"):
                for col in k_obj.__table__.columns:
                    flattened[col.name] = getattr(k_obj, col.name)
            elif isinstance(k_obj, dict):
                flattened.update(k_obj)
                
        # Copy other fields
        for field in ["parent_chunk_count", "child_chunk_count", "costs"]:
            if field in data:
                flattened[field] = data[field]
                
        # Serialize source detail
        detail = data.get("source_detail")
        if detail:
            if not isinstance(detail, dict) and hasattr(detail, "__table__"):
                d_dict = {}
                for column in detail.__table__.columns:
                    val = getattr(detail, column.name)
                    if isinstance(val, (UUID, datetime)):
                        val = str(val)
                    d_dict[column.name] = val
                flattened["source_detail"] = d_dict
            else:
                flattened["source_detail"] = detail
        else:
            flattened["source_detail"] = None
            
        return flattened

class KnowledgeListResponse(BaseModel):
    items: List[KnowledgeResponse]
    total: int
    limit: int
    offset: int

class ProcessingStatusResponse(BaseModel):
    id: UUID
    status: KnowledgeStatus
    progress: Optional[int] = 0
    error_message: Optional[str] = None
    
    model_config = ConfigDict(from_attributes=True)

class URLCreateRequest(BaseModel):
    url: str
    update_frequency: Optional[int] = None
    company_id: Optional[UUID] = None

class URLUpdateRequest(BaseModel):
    url: str
    update_frequency: Optional[int] = None

class FAQCreateRequest(BaseModel):
    question: str
    answer: str
    company_id: Optional[UUID] = None

class FAQUpdateRequest(BaseModel):
    question: str
    answer: str

class ArticleCreateRequest(BaseModel):
    title: str
    content: str
    company_id: Optional[UUID] = None

class ArticleUpdateRequest(BaseModel):
    title: str
    content: str


class ChildChunkSchema(BaseModel):
    id: UUID
    chunk_index: int
    content: str
    token_count: Optional[int] = None
    embedding_cost: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class ParentChunkResponse(BaseModel):
    id: UUID
    chunk_index: int
    content: str
    metadata: Dict[str, Any] = {}
    child_chunks: List[ChildChunkSchema] = []

    model_config = ConfigDict(from_attributes=True)

