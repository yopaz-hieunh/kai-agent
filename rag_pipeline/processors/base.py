import tiktoken
from abc import ABC, abstractmethod
from typing import List, Dict, Any
from langchain_text_splitters import RecursiveCharacterTextSplitter
from shared.config import settings

class ParentChunkData:
    def __init__(self, content: str, chunk_index: int, metadata: Dict[str, Any] = None):
        self.content = content
        self.chunk_index = chunk_index
        self.metadata = metadata or {}

class ChildChunkData:
    def __init__(self, content: str, chunk_index: int):
        self.content = content
        self.chunk_index = chunk_index

class BaseProcessor(ABC):
    def __init__(self):
        # Initialize tiktoken encoder
        try:
            self.encoder = tiktoken.get_encoding("cl100k_base")
        except Exception:
            self.encoder = tiktoken.encoding_for_model("gpt-4")

    def count_tokens(self, text: str) -> int:
        return len(self.encoder.encode(text))

    @abstractmethod
    async def extract_text(self, file_path: str) -> str:
        """Extract raw text or Markdown representation from the file."""
        pass

    @abstractmethod
    async def create_parent_chunks(self, content: str, file_name: str) -> List[ParentChunkData]:
        """Split raw content into parent chunks."""
        pass

    async def create_child_chunks(self, parent_content: str) -> List[ChildChunkData]:
        """
        Split a parent chunk's content into smaller child chunks.
        """
        # Using from_tiktoken_encoder to ensure splitting is based on token counts
        splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            model_name="text-embedding-3-small",
            chunk_size=settings.MAX_CHILD_TOKENS,
            chunk_overlap=settings.CHILD_OVERLAP_TOKENS,
            separators=["\n\n", "\n", " ", ""]
        )
        
        # Split text
        chunks = splitter.split_text(parent_content)
        
        # Wrap into ChildChunkData
        return [
            ChildChunkData(content=chunk, chunk_index=idx)
            for idx, chunk in enumerate(chunks)
        ]
