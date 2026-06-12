import pytest
from unittest.mock import MagicMock, patch
from rag_pipeline.processors.url_processor import URLProcessor

@pytest.mark.asyncio
async def test_url_processor_mock_fallback():
    # If API key is empty or starts with fc-mock, it should return mock content
    from shared.config import settings
    with patch.object(settings, "FIRECRAWL_API_KEY", ""):
        processor = URLProcessor()
        content = await processor.scrape_url("https://example.com/test-page")
        assert "Mock Content for https://example.com/test-page" in content
        
        chunks = await processor.create_parent_chunks(content, "https://example.com/test-page")
        assert len(chunks) > 0
        assert chunks[0].metadata["source"] == "https://example.com/test-page"
        assert chunks[0].metadata["type"] == "url"

@pytest.mark.asyncio
async def test_url_processor_with_api_v2_response():
    # Patch FirecrawlApp and its scrape to return simulated output
    with patch("rag_pipeline.processors.url_processor.FirecrawlApp") as mock_class:
        mock_app = MagicMock()
        mock_app.scrape.return_value = {"markdown": "# Real Scraped Page\n\nHello, world!"}
        mock_class.return_value = mock_app
        
        # Override config settings to use a mock non-dev key so it instantiates
        from shared.config import settings
        with patch.object(settings, "FIRECRAWL_API_KEY", "fc-real-key-123"):
            processor = URLProcessor()
            assert processor.app == mock_app
            
            content = await processor.scrape_url("https://google.com")
            assert content == "# Real Scraped Page\n\nHello, world!"
            mock_app.scrape.assert_called_once_with("https://google.com", formats=["markdown"])
