from pydantic import BaseModel, ConfigDict, model_validator
from uuid import UUID
from datetime import datetime
from typing import Optional, Any, Dict
from rag_pipeline.models import DocumentStatus, DocumentType

class DocumentBase(BaseModel):
    title: str
    file_type: DocumentType
    storage_url: Optional[str] = None
    status: DocumentStatus
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = {}

class DocumentResponse(DocumentBase):
    id: UUID
    file_hash: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def from_orm_custom(cls, data: Any) -> Any:
        if not isinstance(data, dict) and hasattr(data, "id"):
            res = {
                "id": data.id,
                "title": data.title,
                "file_type": data.file_type,
                "file_hash": data.file_hash,
                "storage_url": data.storage_url,
                "status": data.status,
                "error_message": data.error_message,
                "metadata": getattr(data, "metadata_", {}) or {},
                "created_at": data.created_at,
                "updated_at": data.updated_at,
            }
            # Carry over extra attributes if present (e.g. for DocumentDetailResponse)
            for attr in ["parent_chunk_count", "child_chunk_count"]:
                if hasattr(data, attr):
                    res[attr] = getattr(data, attr)
            return res
        return data

class DocumentDetailResponse(DocumentResponse):
    parent_chunk_count: int
    child_chunk_count: int

class ProcessingStatusResponse(BaseModel):
    id: UUID
    status: DocumentStatus
    error_message: Optional[str] = None
    
    model_config = ConfigDict(from_attributes=True)
