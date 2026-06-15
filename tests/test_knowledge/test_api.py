import pytest
import os
import httpx
from unittest.mock import patch, MagicMock
from uuid import uuid4
from rag_pipeline.models import SourceType, KnowledgeStatus

# Mark all tests in this file as asyncio tests
pytestmark = pytest.mark.asyncio(loop_scope="function")

@pytest.fixture
def mock_tasks():
    with patch("rag_pipeline.tasks.process_file_knowledge.delay") as mock_file, \
         patch("rag_pipeline.tasks.process_url_knowledge.delay") as mock_url, \
         patch("rag_pipeline.tasks.process_faq_knowledge.delay") as mock_faq, \
         patch("rag_pipeline.tasks.process_article_knowledge.delay") as mock_art:
        yield {
            "file": mock_file,
            "url": mock_url,
            "faq": mock_faq,
            "article": mock_art
        }

async def test_api_create_faq(client: httpx.AsyncClient, mock_tasks):
    payload = {
        "question": "What is the capital of France?",
        "answer": "Paris",
        "company_id": str(uuid4())
    }
    response = await client.post("/api/v1/knowledge/faq", json=payload)
    assert response.status_code == 201
    
    data = response.json()
    assert data["name"] == payload["question"]
    assert data["source_type"] == "faq"
    assert data["status"] == "PENDING"
    assert data["id"] is not None
    assert data["source_id"] is not None
    
    mock_tasks["faq"].assert_called_once_with(data["id"])

async def test_api_create_article(client: httpx.AsyncClient, mock_tasks):
    payload = {
        "title": "Celery & Redis Guide",
        "content": "Celery is an asynchronous task queue...",
        "company_id": str(uuid4())
    }
    response = await client.post("/api/v1/knowledge/article", json=payload)
    assert response.status_code == 201
    
    data = response.json()
    assert data["name"] == payload["title"]
    assert data["source_type"] == "article"
    
    mock_tasks["article"].assert_called_once_with(data["id"])

async def test_api_create_url(client: httpx.AsyncClient, mock_tasks):
    payload = {
        "url": "https://fastapi.tiangolo.com",
        "update_frequency": 60,
        "company_id": str(uuid4())
    }
    response = await client.post("/api/v1/knowledge/url", json=payload)
    assert response.status_code == 201
    
    data = response.json()
    assert data["name"] == payload["url"]
    assert data["source_type"] == "url"
    
    mock_tasks["url"].assert_called_once_with(data["id"])

async def test_api_upload_file(client: httpx.AsyncClient, mock_tasks):
    # Mock file upload
    file_content = b"This is some file content in a text file."
    files = {"file": ("test_upload.txt", file_content, "text/plain")}
    
    # Send post request
    response = await client.post("/api/v1/knowledge/file/upload", files=files)
    assert response.status_code == 201
    
    data = response.json()
    assert data["name"] == "test_upload.txt"
    assert data["source_type"] == "file"
    assert data["storage_url"] is not None
    
    mock_tasks["file"].assert_called_once_with(data["id"])
    
    # Clean up physical file uploaded
    if "storage_url" in data and data["storage_url"]:
        if os.path.exists(data["storage_url"]):
            os.remove(data["storage_url"])

async def test_api_list_knowledge(client: httpx.AsyncClient, mock_tasks):
    # Create some mock records first via endpoints
    await client.post("/api/v1/knowledge/faq", json={"question": "Q1", "answer": "A1"})
    await client.post("/api/v1/knowledge/article", json={"title": "Art1", "content": "Cont1"})
    
    response = await client.get("/api/v1/knowledge")
    assert response.status_code == 200
    
    data = response.json()
    assert data["total"] >= 2
    assert len(data["items"]) >= 2
    
    # Test query filters
    response_filter = await client.get("/api/v1/knowledge?source_type=faq")
    assert response_filter.status_code == 200
    data_filter = response_filter.json()
    for item in data_filter["items"]:
        assert item["source_type"] == "faq"

async def test_api_delete_and_status(client: httpx.AsyncClient, mock_tasks):
    # Create a record
    response = await client.post("/api/v1/knowledge/faq", json={"question": "To Delete", "answer": "Delete me"})
    data = response.json()
    k_id = data["id"]
    
    # Get status
    status_resp = await client.get(f"/api/v1/knowledge/{k_id}/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "PENDING"
    
    # Get details
    detail_resp = await client.get(f"/api/v1/knowledge/{k_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["id"] == k_id
    assert detail_resp.json()["source_detail"]["question"] == "To Delete"
    
    # Delete
    delete_resp = await client.delete(f"/api/v1/knowledge/{k_id}")
    assert delete_resp.status_code == 204
    
    # Get status of deleted record should return 404
    status_resp = await client.get(f"/api/v1/knowledge/{k_id}/status")
    assert status_resp.status_code == 404

async def test_api_reprocess(client: httpx.AsyncClient, mock_tasks):
    response = await client.post("/api/v1/knowledge/faq", json={"question": "Reprocess", "answer": "Test"})
    data = response.json()
    k_id = data["id"]
    
    # Reset mock task count
    mock_tasks["faq"].reset_mock()
    
    reprocess_resp = await client.post(f"/api/v1/knowledge/{k_id}/reprocess")
    assert reprocess_resp.status_code == 200
    assert reprocess_resp.json()["status"] == "PENDING"
    
    mock_tasks["faq"].assert_called_once_with(k_id)

async def test_api_updates(client: httpx.AsyncClient, mock_tasks):
    # 1. Update FAQ
    faq_resp = await client.post("/api/v1/knowledge/faq", json={"question": "Old Q", "answer": "Old A"})
    faq_data = faq_resp.json()
    faq_id = faq_data["source_id"]
    
    # Reset mock
    mock_tasks["faq"].reset_mock()
    
    update_faq_resp = await client.put(f"/api/v1/knowledge/faq/{faq_id}", json={"question": "New Q", "answer": "New A"})
    assert update_faq_resp.status_code == 200
    assert update_faq_resp.json()["name"] == "New Q"
    mock_tasks["faq"].assert_called_once()
    
    # 2. Update Article
    art_resp = await client.post("/api/v1/knowledge/article", json={"title": "Old T", "content": "Old C"})
    art_data = art_resp.json()
    art_id = art_data["source_id"]
    
    # Reset mock
    mock_tasks["article"].reset_mock()
    
    update_art_resp = await client.put(f"/api/v1/knowledge/article/{art_id}", json={"title": "New T", "content": "New C"})
    assert update_art_resp.status_code == 200
    assert update_art_resp.json()["name"] == "New T"
    mock_tasks["article"].assert_called_once()
    
    # 3. Update URL
    url_resp = await client.post("/api/v1/knowledge/url", json={"url": "https://old-url.com"})
    url_data = url_resp.json()
    url_id = url_data["source_id"]
    
    # Reset mock
    mock_tasks["url"].reset_mock()
    
    update_url_resp = await client.put(f"/api/v1/knowledge/url/{url_id}", json={"url": "https://new-url.com", "update_frequency": 30})
    assert update_url_resp.status_code == 200
    assert update_url_resp.json()["name"] == "https://new-url.com"
    mock_tasks["url"].assert_called_once()


async def test_api_get_chunks(client: httpx.AsyncClient, mock_tasks):
    # Create a record
    response = await client.post("/api/v1/knowledge/faq", json={"question": "Test Chunks", "answer": "Test Chunks Answer"})
    assert response.status_code == 201
    k_id = response.json()["id"]

    # Get chunks (should return empty list since worker task hasn't executed)
    chunks_resp = await client.get(f"/api/v1/knowledge/{k_id}/chunks")
    assert chunks_resp.status_code == 200
    assert isinstance(chunks_resp.json(), list)
    assert len(chunks_resp.json()) == 0

