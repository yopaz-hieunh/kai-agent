import pytest
from unittest.mock import patch, AsyncMock
from sqlalchemy.orm import Session
import os

from rag_pipeline.models import (
    Knowledge, File, WebUrl, Faq, Article,
    ParentChunk, ChildChunk, KnowledgeCost, KnowledgeStatus, SourceType
)
from rag_pipeline.tasks import (
    process_file_knowledge, process_url_knowledge,
    process_faq_knowledge, process_article_knowledge
)

@pytest.fixture
def mock_embed_texts():
    with patch("rag_pipeline.tasks.EmbeddingService.embed_texts", new_callable=AsyncMock) as mock:
        # Return a list of 1536D vectors matching the number of input texts
        mock.side_effect = lambda texts: [[0.1] * 1536 for _ in texts]
        yield mock

def test_process_faq_task(sync_db: Session, mock_embed_texts):
    # Create FAQ source
    faq = Faq(question="Who is Gemini?", answer="Gemini is a family of AI models developed by Google.")
    sync_db.add(faq)
    sync_db.flush()
    
    # Create Knowledge
    knowledge = Knowledge(
        source_id=faq.id,
        source_type=SourceType.FAQ,
        name=faq.question,
        status=KnowledgeStatus.PENDING
    )
    sync_db.add(knowledge)
    sync_db.commit()
    
    # Execute Celery task directly
    process_faq_knowledge(str(knowledge.id))
    
    # Refresh DB session to see updates
    sync_db.expire_all()
    
    knowledge_db = sync_db.query(Knowledge).filter(Knowledge.id == knowledge.id).first()
    assert knowledge_db.status == KnowledgeStatus.COMPLETED
    assert knowledge_db.progress == 100
    assert knowledge_db.error_message is None
    
    # Check parent and child chunks
    parents = sync_db.query(ParentChunk).filter(ParentChunk.knowledge_id == knowledge.id).all()
    assert len(parents) == 1
    assert "Question: Who is Gemini?" in parents[0].content
    
    children = sync_db.query(ChildChunk).filter(ChildChunk.parent_chunk_id == parents[0].id).all()
    assert len(children) > 0
    assert len(children[0].embedding) == 1536
    
    # Check cost was recorded
    costs = sync_db.query(KnowledgeCost).filter(KnowledgeCost.knowledge_id == knowledge.id).all()
    assert len(costs) == 1
    assert costs[0].cost_type == "embedding"
    assert costs[0].amount > 0

def test_process_article_task(sync_db: Session, mock_embed_texts):
    article = Article(content="This is a simple text article to verify celery processing.")
    sync_db.add(article)
    sync_db.flush()
    
    knowledge = Knowledge(
        source_id=article.id,
        source_type=SourceType.ARTICLE,
        name="Simple Article",
        status=KnowledgeStatus.PENDING
    )
    sync_db.add(knowledge)
    sync_db.commit()
    
    process_article_knowledge(str(knowledge.id))
    
    sync_db.expire_all()
    knowledge_db = sync_db.query(Knowledge).filter(Knowledge.id == knowledge.id).first()
    assert knowledge_db.status == KnowledgeStatus.COMPLETED
    
    parents = sync_db.query(ParentChunk).filter(ParentChunk.knowledge_id == knowledge.id).all()
    assert len(parents) == 1
    assert "celery processing" in parents[0].content

def test_process_url_task(sync_db: Session, mock_embed_texts):
    web_url = WebUrl(url="https://gemini.google/news")
    sync_db.add(web_url)
    sync_db.flush()
    
    knowledge = Knowledge(
        source_id=web_url.id,
        source_type=SourceType.URL,
        name=web_url.url,
        status=KnowledgeStatus.PENDING
    )
    sync_db.add(knowledge)
    sync_db.commit()
    
    process_url_knowledge(str(knowledge.id))
    
    sync_db.expire_all()
    knowledge_db = sync_db.query(Knowledge).filter(Knowledge.id == knowledge.id).first()
    assert knowledge_db.status == KnowledgeStatus.COMPLETED
    
    parents = sync_db.query(ParentChunk).filter(ParentChunk.knowledge_id == knowledge.id).all()
    assert len(parents) > 0

def test_process_file_task(sync_db: Session, mock_embed_texts):
    # Write a temporary text file for the task to process
    temp_file_path = "uploads/test_celery_temp.txt"
    os.makedirs("uploads", exist_ok=True)
    with open(temp_file_path, "w", encoding="utf-8") as f:
        f.write("Hello from a physical text file for testing celery worker tasks.")
        
    try:
        db_file = File(
            storage_key=temp_file_path,
            original_filename="test_celery_temp.txt",
            content_type="text/plain",
            size_bytes=100
        )
        sync_db.add(db_file)
        sync_db.flush()
        
        knowledge = Knowledge(
            source_id=db_file.id,
            source_type=SourceType.FILE,
            name="test_celery_temp.txt",
            storage_url=temp_file_path,
            status=KnowledgeStatus.PENDING
        )
        sync_db.add(knowledge)
        sync_db.commit()
        
        process_file_knowledge(str(knowledge.id))
        
        sync_db.expire_all()
        knowledge_db = sync_db.query(Knowledge).filter(Knowledge.id == knowledge.id).first()
        assert knowledge_db.status == KnowledgeStatus.COMPLETED
        
        parents = sync_db.query(ParentChunk).filter(ParentChunk.knowledge_id == knowledge.id).all()
        assert len(parents) == 1
        assert "physical text file" in parents[0].content
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)

def test_process_task_failure_recording(sync_db: Session):
    web_url = WebUrl(url="https://invalid-non-existent-url-testing.com")
    sync_db.add(web_url)
    sync_db.flush()
    
    knowledge = Knowledge(
        source_id=web_url.id,
        source_type=SourceType.URL,
        name=web_url.url,
        status=KnowledgeStatus.PENDING
    )
    sync_db.add(knowledge)
    sync_db.commit()
    
    with patch("rag_pipeline.processors.url_processor.URLProcessor.scrape_url", side_effect=ValueError("Test Scrape Failure")), \
         patch("rag_pipeline.tasks.process_url_knowledge.retry") as mock_retry, \
         patch.object(sync_db, "rollback") as mock_rollback:
         
        # Simulate final retry attempt
        process_url_knowledge.request.retries = 3
        process_url_knowledge.max_retries = 3
        
        # Execute task directly
        with pytest.raises(ValueError, match="Test Scrape Failure"):
            process_url_knowledge(str(knowledge.id))
        
        sync_db.expire_all()
        knowledge_db = sync_db.query(Knowledge).filter(Knowledge.id == knowledge.id).first()
        
        assert knowledge_db.status == KnowledgeStatus.FAILED
        assert "Test Scrape Failure" in knowledge_db.error_message
        assert not mock_retry.called


def test_process_multimodal_video_task(sync_db: Session, mock_embed_texts):
    from rag_pipeline.tasks import process_multimodal_video_knowledge
    
    db_file = File(
        storage_key="test_data/mock_video.mp4",
        original_filename="mock_video.mp4",
        content_type="video/mp4",
        size_bytes=1000
    )
    sync_db.add(db_file)
    sync_db.flush()
    
    knowledge = Knowledge(
        source_id=db_file.id,
        source_type=SourceType.FILE,
        name="mock_video.mp4",
        storage_url="test_data/mock_video.mp4",
        status=KnowledgeStatus.PENDING
    )
    sync_db.add(knowledge)
    sync_db.commit()
    
    with patch("rag_pipeline.tasks.extract_video_frames", return_value=["base64image1", "base64image2"]) as mock_frames, \
         patch("rag_pipeline.tasks.MediaProcessor.extract_text", new_callable=AsyncMock, return_value="Mock Video Transcript") as mock_extract, \
         patch("openai.resources.chat.completions.Completions.create") as mock_openai_create:
         
        # Mock OpenAI response
        from unittest.mock import MagicMock
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "# Simulated Video Analysis\nThis is a mock vision analysis content."
        mock_response.usage = MagicMock()
        mock_response.usage.prompt_tokens = 100
        mock_response.usage.completion_tokens = 50
        mock_openai_create.return_value = mock_response
         
        process_multimodal_video_knowledge(str(knowledge.id))

        
        sync_db.expire_all()
        knowledge_db = sync_db.query(Knowledge).filter(Knowledge.id == knowledge.id).first()
        assert knowledge_db.status == KnowledgeStatus.COMPLETED
        assert knowledge_db.progress == 100
        
        parents = sync_db.query(ParentChunk).filter(ParentChunk.knowledge_id == knowledge.id).all()
        assert len(parents) > 0
        assert parents[0].metadata_["type"] == "multimodal_video"
        
        # Verify chunks created
        children = sync_db.query(ChildChunk).join(ParentChunk).filter(ParentChunk.knowledge_id == knowledge.id).all()
        assert len(children) > 0

        # Verify LLM analysis cost record was created
        costs = sync_db.query(KnowledgeCost).filter(KnowledgeCost.knowledge_id == knowledge.id).all()
        llm_costs = [c for c in costs if c.cost_type == "llm_analysis"]
        assert len(llm_costs) == 1
        assert llm_costs[0].amount >= 0
        assert llm_costs[0].details["model"] == "gpt-5"
