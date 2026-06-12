import pytest
from sqlalchemy.orm import Session
from uuid import uuid4

from rag_pipeline.models import (
    Folder, Knowledge, File, WebUrl, Faq, Article,
    KnowledgeCost, ParentChunk, ChildChunk, KnowledgeStatus, SourceType
)

def test_create_folder(sync_db: Session):
    folder = Folder(name="Test Folder", description="Test Description")
    sync_db.add(folder)
    sync_db.commit()
    
    assert folder.id is not None
    assert folder.status == "active"
    assert folder.is_deleted is False

def test_create_knowledge_and_sources(sync_db: Session):
    # 1. Create File source
    file_src = File(
        storage_key="uploads/test.txt",
        original_filename="test.txt",
        content_type="text/plain",
        size_bytes=100
    )
    sync_db.add(file_src)
    sync_db.flush()
    
    # 2. Create Knowledge referencing File
    knowledge = Knowledge(
        source_id=file_src.id,
        source_type=SourceType.FILE,
        name="test.txt",
        status=KnowledgeStatus.PENDING
    )
    sync_db.add(knowledge)
    sync_db.commit()
    
    assert knowledge.id is not None
    assert knowledge.source_id == file_src.id
    assert knowledge.status == KnowledgeStatus.PENDING
    assert knowledge.is_deleted is False

def test_create_faq_and_cost(sync_db: Session):
    faq = Faq(question="What is this?", answer="This is a test FAQ")
    sync_db.add(faq)
    sync_db.flush()
    
    knowledge = Knowledge(
        source_id=faq.id,
        source_type=SourceType.FAQ,
        name=faq.question,
        status=KnowledgeStatus.COMPLETED
    )
    sync_db.add(knowledge)
    sync_db.flush()
    
    cost = KnowledgeCost(
        knowledge_id=knowledge.id,
        cost_type="embedding",
        amount=0.00005,
        token_count=2500
    )
    sync_db.add(cost)
    sync_db.commit()
    
    assert faq.id is not None
    assert cost.id is not None
    assert float(cost.amount) == 0.00005
    assert cost.token_count == 2500

def test_parent_and_child_chunks(sync_db: Session):
    article = Article(content="This is some article content that will be chunked")
    sync_db.add(article)
    sync_db.flush()
    
    knowledge = Knowledge(
        source_id=article.id,
        source_type=SourceType.ARTICLE,
        name="Test Article",
        status=KnowledgeStatus.COMPLETED
    )
    sync_db.add(knowledge)
    sync_db.flush()
    
    parent = ParentChunk(
        knowledge_id=knowledge.id,
        content="This is some article content that will be chunked",
        chunk_index=0
    )
    sync_db.add(parent)
    sync_db.flush()
    
    # Mock a 1536D embedding vector
    mock_vector = [0.1] * 1536
    child = ChildChunk(
        parent_chunk_id=parent.id,
        content="This is some article content",
        embedding=mock_vector,
        chunk_index=0,
        token_count=5,
        embedding_cost=0.00001
    )
    sync_db.add(child)
    sync_db.commit()
    
    assert parent.id is not None
    assert child.id is not None
    assert len(child.embedding) == 1536
