import enum
from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, UniqueConstraint, Enum as SQLEnum, text, func, Numeric
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector

from shared.database import Base

class DocumentStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class DocumentType(str, enum.Enum):
    PDF = "PDF"
    DOCX = "DOCX"
    TXT = "TXT"
    CSV = "CSV"
    XLSX = "XLSX"
    MP3 = "MP3"
    MP4 = "MP4"
    MOV = "MOV"
    OTHER = "OTHER"

class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    title = Column(String(255), nullable=False)
    file_type = Column(SQLEnum(DocumentType), nullable=False)
    file_hash = Column(String(64), nullable=True, unique=True, index=True) # For deduplication
    storage_url = Column(Text, nullable=True)
    status = Column(SQLEnum(DocumentStatus), nullable=False, server_default=DocumentStatus.PENDING.value)
    error_message = Column(Text, nullable=True)
    metadata_ = Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime, nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

    # Relationships
    parent_chunks = relationship("ParentChunk", back_populates="document", cascade="all, delete-orphan", passive_deletes=True)

class ParentChunk(Base):
    __tablename__ = "parent_chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    metadata_ = Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())

    # Relationships
    document = relationship("Document", back_populates="parent_chunks")
    child_chunks = relationship("ChildChunk", back_populates="parent_chunk", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="unique_parent_chunk_index"),
    )

class ChildChunk(Base):
    __tablename__ = "child_chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    parent_chunk_id = Column(UUID(as_uuid=True), ForeignKey("parent_chunks.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1536), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    token_count = Column(Integer, nullable=True)
    embedding_cost = Column(Numeric(precision=12, scale=10), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())

    # Relationships
    parent_chunk = relationship("ParentChunk", back_populates="child_chunks")
