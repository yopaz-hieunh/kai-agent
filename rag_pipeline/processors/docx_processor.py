import logging
from typing import List
from markitdown import MarkItDown
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from rag_pipeline.processors.base import BaseProcessor, ParentChunkData
from shared.config import settings

logger = logging.getLogger(__name__)


class DOCXProcessor(BaseProcessor):
    async def extract_text(self, file_path: str) -> str:
        """Converts DOCX to Markdown using MarkItDown."""
        logger.info(
            f"[DOCXProcessor] Converting DOCX file to Markdown: {file_path}")
        try:
            md = MarkItDown()
            result = md.convert(file_path)
            content = result.text_content
            logger.info(
                f"[DOCXProcessor] Conversion complete for {file_path} (Length: {len(content)} chars)")
            return content
        except Exception as e:
            logger.error(
                f"[DOCXProcessor] Failed to convert DOCX {file_path}: {e}")
            raise

    async def create_parent_chunks(self, content: str, file_name: str) -> List[ParentChunkData]:
        logger.info(
            f"[DOCXProcessor] Splitting DOCX Markdown content by headers...")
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
            f"[DOCXProcessor] Structural header split found {len(sections)} sections.")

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
            metadata["source"] = file_name
            metadata["type"] = "docx"

            section_tokens = self.count_tokens(section_content)
            logger.debug(
                f"[DOCXProcessor] Section {idx}: headers={section.metadata}, tokens={section_tokens}")

            # Check size in tokens
            if section_tokens <= settings.MAX_PARENT_TOKENS:
                parent_chunks.append(
                    ParentChunkData(content=section_content,
                                    chunk_index=chunk_idx, metadata=metadata)
                )
                chunk_idx += 1
            else:
                logger.info(
                    f"[DOCXProcessor] Section {idx} is too large ({section_tokens} tokens). Splitting further using RecursiveCharacterTextSplitter...")
                # Split section further
                sub_chunks = size_splitter.split_text(section_content)
                logger.info(
                    f"[DOCXProcessor] Section {idx} split into {len(sub_chunks)} sub-chunks.")
                for sub_idx, sub_chunk in enumerate(sub_chunks):
                    parent_chunks.append(
                        ParentChunkData(
                            content=sub_chunk, chunk_index=chunk_idx, metadata=metadata)
                    )
                    logger.debug(
                        f"[DOCXProcessor] Sub-chunk {sub_idx} of Section {idx}: {self.count_tokens(sub_chunk)} tokens")
                    chunk_idx += 1

        logger.info(
            f"[DOCXProcessor] Total parent chunks created: {len(parent_chunks)}")
        return parent_chunks
