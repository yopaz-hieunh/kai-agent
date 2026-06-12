import logging
from typing import List, Dict, Any
from firecrawl import FirecrawlApp
from langchain_text_splitters import RecursiveCharacterTextSplitter, MarkdownHeaderTextSplitter
from rag_pipeline.processors.base import BaseProcessor, ParentChunkData
from shared.config import settings

logger = logging.getLogger(__name__)


class URLProcessor(BaseProcessor):
    def __init__(self):
        super().__init__()
        self.api_key = settings.FIRECRAWL_API_KEY
        self.app = None
        if self.api_key and not self.api_key.startswith("fc-mock"):
            try:
                self.app = FirecrawlApp(api_key=self.api_key)
            except Exception as e:
                logger.error(
                    f"[URLProcessor] Failed to initialize FirecrawlApp: {e}")

    async def scrape_url(self, url: str) -> str:
        """Scrape the given URL using Firecrawl and return its markdown content."""
        logger.info(f"[URLProcessor] Starting scrape for URL: {url}")

        # Fallback for testing/mock mode
        if not self.app or not self.api_key or self.api_key.startswith("fc-mock"):
            logger.warning(
                "[URLProcessor] Mock mode active: returning mock markdown content.")
            return f"# Mock Content for {url}\n\nThis is a mock markdown representation of the page at {url} because no valid Firecrawl API Key was configured."

        try:
            result = self.app.scrape(url, formats=["markdown"])
            if isinstance(result, dict):
                if "markdown" in result:
                    return result["markdown"]
                elif "data" in result and isinstance(result["data"], dict) and "markdown" in result["data"]:
                    return result["data"]["markdown"]
                elif "content" in result:
                    return result["content"]
            elif hasattr(result, "markdown") and result.markdown:
                return result.markdown
            elif hasattr(result, "get"):
                return result.get("markdown") or str(result)

            return str(result)
        except Exception as e:
            logger.error(f"[URLProcessor] Error scraping URL {url}: {e}")
            raise RuntimeError(f"Firecrawl scrape failed: {str(e)}")

    async def extract_text(self, file_path: str) -> str:
        """Not directly used by URLProcessor, but implemented to satisfy BaseProcessor interface."""
        return ""

    async def create_parent_chunks(self, content: str, source_name: str) -> List[ParentChunkData]:
        """Split the markdown content into parent chunks using MarkdownTextSplitter."""

        token_count = self.count_tokens(content)
        logger.info(
            f"[URLProcessor] Splitting content into parent chunks. Total characters: {len(content)}, Est. tokens: {token_count}")

        headers_to_split_on = [
            ("#", "Header 1"),
            ("##", "Header 2"),
            ("###", "Header 3"),
        ]

        header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=headers_to_split_on,
            strip_headers=False
        )

        sections = header_splitter.split_text(content)

        logger.info(
            f"[URLProcessor] Split complete. Generated {len(sections)} sections")

        # Splitter to enforce maximum parent size limits
        size_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name="o200k_base",
            model_name="text-embedding-3-small",
            chunk_size=settings.MAX_PARENT_TOKENS,
            chunk_overlap=settings.PARENT_OVERLAP_TOKENS,
            separators=["\n\n", "\n", " ", ""]
        )

        parent_chunks = []
        chunk_idx = 0
        for idx, section in enumerate(sections):
            section_content = section.page_content
            metadata = section.metadata.copy()
            metadata["source"] = source_name
            metadata["type"] = "url"

            section_tokens = self.count_tokens(section_content)
            logger.debug(
                f"[URLProcessor] Section {idx}: headers={section.metadata}, tokens={section_tokens}")

            # Check size in tokens
            if section_tokens <= settings.MAX_PARENT_TOKENS:
                parent_chunks.append(
                    ParentChunkData(content=section_content,
                                    chunk_index=chunk_idx, metadata=metadata)
                )
                chunk_idx += 1
            else:
                logger.info(
                    f"[URLProcessor] Section {idx} is too large ({section_tokens} tokens). Splitting further using RecursiveCharacterTextSplitter...")
                # Split section further
                sub_chunks = size_splitter.split_text(section_content)
                logger.info(
                    f"[URLProcessor] Section {idx} split into {len(sub_chunks)} sub-chunks.")
                for sub_idx, sub_chunk in enumerate(sub_chunks):
                    parent_chunks.append(
                        ParentChunkData(
                            content=sub_chunk, chunk_index=chunk_idx, metadata=metadata)
                    )
                    logger.debug(
                        f"[URLProcessor] Sub-chunk {sub_idx} of Section {idx}: {self.count_tokens(sub_chunk)} tokens")
                    chunk_idx += 1

        logger.info(
            f"[URLProcessor] Total parent chunks created: {len(parent_chunks)}")
        return parent_chunks
