import logging
from typing import List
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rag_pipeline.processors.base import BaseProcessor, ParentChunkData
from shared.config import settings

logger = logging.getLogger(__name__)

class TXTProcessor(BaseProcessor):
    async def extract_text(self, file_path: str) -> str:
        """Reads plain text files. Supports falling back to common encodings."""
        encodings = ["utf-8", "latin-1", "utf-16"]
        logger.info(f"[TXTProcessor] Starting text extraction for file: {file_path}")
        for encoding in encodings:
            try:
                logger.debug(f"[TXTProcessor] Trying to read with encoding: {encoding}")
                with open(file_path, "r", encoding=encoding) as f:
                    content = f.read()
                    logger.info(f"[TXTProcessor] Successfully read file {file_path} using encoding: {encoding} (Length: {len(content)} chars)")
                    return content
            except UnicodeDecodeError as e:
                logger.debug(f"[TXTProcessor] Encoding {encoding} failed for {file_path}: {e}")
                continue
        # If all fail, read bytes and replace errors
        logger.warning(f"[TXTProcessor] All standard encodings failed. Falling back to utf-8 with error replacement.")
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
            logger.info(f"[TXTProcessor] Read file {file_path} using utf-8 replacement (Length: {len(content)} chars)")
            return content

    async def create_parent_chunks(self, content: str, file_name: str) -> List[ParentChunkData]:
        """Splits raw text into parent chunks using RecursiveCharacterTextSplitter."""
        token_count = self.count_tokens(content)
        logger.info(f"[TXTProcessor] Splitting content into parent chunks. Total characters: {len(content)}, Est. tokens: {token_count}")
        splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name="o200k_base",
            model_name="text-embedding-3-small",
            chunk_size=settings.MAX_PARENT_TOKENS,
            chunk_overlap=settings.PARENT_OVERLAP_TOKENS,
            separators=["\n\n", "\n", " ", ""]
        )
        
        chunks = splitter.split_text(content)
        logger.info(f"[TXTProcessor] Split complete. Generated {len(chunks)} parent chunks.")
        
        parent_chunks = []
        for idx, chunk_content in enumerate(chunks):
            # Attach simple metadata about source file
            metadata = {"source": file_name, "type": "txt"}
            parent_chunks.append(
                ParentChunkData(content=chunk_content, chunk_index=idx, metadata=metadata)
            )
            logger.debug(f"[TXTProcessor] Parent Chunk #{idx}: {self.count_tokens(chunk_content)} tokens")
            
        return parent_chunks
