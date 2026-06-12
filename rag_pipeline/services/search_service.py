import logging
import time
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from rag_pipeline.models import Knowledge, ParentChunk, ChildChunk
from rag_pipeline.api.schemas.search import SearchResult
from rag_pipeline.services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)


class SearchService:
    def __init__(self):
        self.embedding_service = EmbeddingService()

    async def search(self, query: str, top_k: int = 5, db: AsyncSession = None, threshold: float = 0.5) -> List[SearchResult]:
        """
        Embeds the query text and performs similarity search on child chunks.
        Returns parent chunks context for the best matching child chunks.
        """
        if not db:
            raise ValueError("Database session is required")

        logger.info(
            f"[Search] Executing similarity search for query: '{query}' (top_k: {top_k}, threshold: {threshold})")
        start_time = time.time()

        # 1. Embed query text
        query_vector = await self.embedding_service.embed_single(query)
        if not query_vector:
            logger.warning(f"[Search] Failed to embed query: '{query}'")
            return []

        # 2. Perform Cosine Similarity Search using pgvector
        # pgvector <=> operator computes cosine distance.
        # Cosine Similarity = 1 - Cosine Distance.
        cosine_distance = ChildChunk.embedding.cosine_distance(query_vector)
        similarity_score = 1.0 - cosine_distance

        stmt = (
            select(
                ChildChunk.id.label("child_chunk_id"),
                ChildChunk.content.label("child_content"),
                ParentChunk.id.label("parent_chunk_id"),
                ParentChunk.content.label("parent_content"),
                Knowledge.name.label("document_title"),
                Knowledge.id.label("document_id"),
                similarity_score.label("score"),
                ChildChunk.token_count.label("token_count"),
                ChildChunk.embedding_cost.label("embedding_cost"),
                ParentChunk.metadata_.label("parent_metadata")
            )
            .join(ParentChunk, ChildChunk.parent_chunk_id == ParentChunk.id)
            .join(Knowledge, ParentChunk.knowledge_id == Knowledge.id)
            .where(similarity_score >= threshold, Knowledge.is_deleted == False)
            .order_by(cosine_distance)
            .limit(top_k)
        )

        result = await db.execute(stmt)
        rows = result.all()

        search_results = []
        for row in rows:
            # Map database row columns to SearchResult schema
            search_results.append(
                SearchResult(
                    score=float(row.score),
                    child_chunk_id=row.child_chunk_id,
                    child_content=row.child_content,
                    parent_chunk_id=row.parent_chunk_id,
                    parent_content=row.parent_content,
                    document_title=row.document_title,
                    document_id=row.document_id,
                    token_count=row.token_count,
                    embedding_cost=float(
                        row.embedding_cost) if row.embedding_cost is not None else None,
                    metadata=row.parent_metadata or {}
                )
            )

        elapsed_time = time.time() - start_time
        logger.info(
            f"[Search] Similarity search completed in {elapsed_time:.3f}s. Found {len(search_results)} results.")
        return search_results
