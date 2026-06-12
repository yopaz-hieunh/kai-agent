import enum
from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, UniqueConstraint, Enum as SQLEnum, text, func, Numeric, Boolean
from sqlalchemy.dialects.postgresql import UUID, JSONB
from pgvector.sqlalchemy import Vector

from shared.database import Base

class KnowledgeStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class SourceType(str, enum.Enum):
    FILE = "file"
    URL = "url"
    FAQ = "faq"
    ARTICLE = "article"

class Folder(Base):
    __tablename__ = "folders"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    name = Column(String(255), nullable=False)
    description = Column(String(255), nullable=True)
    status = Column(String(50), nullable=False, server_default="active") # active | inactive
    company_id = Column(UUID(as_uuid=True), nullable=True)
    is_deleted = Column(Boolean, nullable=False, server_default=text("false"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

class Knowledge(Base):
    __tablename__ = "knowledges"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    folder_id = Column(UUID(as_uuid=True), ForeignKey("folders.id", ondelete="SET NULL"), nullable=True)
    company_id = Column(UUID(as_uuid=True), nullable=True)
    source_id = Column(UUID(as_uuid=True), nullable=True)
    source_type = Column(SQLEnum(SourceType), nullable=False)
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    tags = Column(Text, nullable=True)
    is_common = Column(Boolean, nullable=False, server_default=text("false"))
    is_deleted = Column(Boolean, nullable=False, server_default=text("false"))
    is_archived = Column(Boolean, nullable=False, server_default=text("false"))
    storage_url = Column(String(1024), nullable=True)
    status = Column(SQLEnum(KnowledgeStatus), nullable=False, server_default=KnowledgeStatus.PENDING.value)
    error_message = Column(Text, nullable=True)
    progress = Column(Integer, nullable=True, server_default=text("0"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

class File(Base):
    __tablename__ = "files"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    storage_key = Column(String(1024), nullable=False)
    original_filename = Column(String(500), nullable=False)
    content_type = Column(String(255), nullable=False)
    size_bytes = Column(Numeric, nullable=True)
    file_kind = Column(String(50), nullable=True) # document|video
    company_id = Column(UUID(as_uuid=True), nullable=True)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    is_deleted = Column(Boolean, nullable=False, server_default=text("false"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

class WebUrl(Base):
    __tablename__ = "web_urls"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    url = Column(String(2048), nullable=False)
    update_frequency = Column(Integer, nullable=True) # in minutes
    updated_message_id = Column(String(255), nullable=True)
    is_deleted = Column(Boolean, nullable=False, server_default=text("false"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

class Faq(Base):
    __tablename__ = "faqs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    question_embedding = Column(Vector(1536), nullable=True)
    is_deleted = Column(Boolean, nullable=False, server_default=text("false"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

class Article(Base):
    __tablename__ = "articles"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    content = Column(Text, nullable=False)
    is_deleted = Column(Boolean, nullable=False, server_default=text("false"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

class KnowledgeCost(Base):
    __tablename__ = "knowledge_costs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    knowledge_id = Column(UUID(as_uuid=True), ForeignKey("knowledges.id", ondelete="CASCADE"), nullable=False)
    cost_type = Column(String(50), nullable=False) # e.g. embedding, crawl, ocr
    amount = Column(Numeric(12, 10), nullable=False)
    token_count = Column(Integer, nullable=True)
    details = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())

class ParentChunk(Base):
    __tablename__ = "parent_chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    knowledge_id = Column(UUID(as_uuid=True), ForeignKey("knowledges.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    metadata_ = Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())

    __table_args__ = (
        UniqueConstraint("knowledge_id", "chunk_index", name="unique_parent_chunk_index"),
    )

class ChildChunk(Base):
    __tablename__ = "child_chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    parent_chunk_id = Column(UUID(as_uuid=True), ForeignKey("parent_chunks.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1536), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    token_count = Column(Integer, nullable=True)
    embedding_cost = Column(Numeric(12, 10), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.current_timestamp())
