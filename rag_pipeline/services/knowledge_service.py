import os
import hashlib
import logging
from uuid import UUID
from fastapi import UploadFile
from sqlalchemy import select, func, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config import settings
from rag_pipeline.models import (
    Knowledge, File, WebUrl, Faq, Article,
    ParentChunk, ChildChunk, KnowledgeCost, KnowledgeStatus, SourceType
)

logger = logging.getLogger(__name__)

class KnowledgeService:
    async def upload_file(
        self,
        file: UploadFile,
        company_id: UUID | None,
        created_by: UUID | None,
        db: AsyncSession,
        process_mode: str = "default"
    ) -> Knowledge:
        """Saves file to disk, creates File + Knowledge records, and dispatches Celery task."""
        file_bytes = await file.read()
        file_name = file.filename or ""
        extension = os.path.splitext(file_name.lower())[1]

        if extension in {".mp3", ".mp4"} and len(file_bytes) > 25 * 1024 * 1024:
            raise ValueError("File MP3/MP4 không được vượt quá 25 MB")

        file_hash = hashlib.sha256(file_bytes).hexdigest()
        unique_file_name = f"{file_hash}_{file_name}"
        file_path = os.path.join(settings.UPLOAD_DIR, unique_file_name)
        
        # Check if file record already exists
        stmt = select(File).where(File.storage_key == file_path, File.is_deleted == False)
        res = await db.execute(stmt)
        existing_file = res.scalar_one_or_none()
        if existing_file:
            raise ValueError(f"File đã tồn tại trong hệ thống: {file_name}")
            
        with open(file_path, "wb") as f:
            f.write(file_bytes)

        file_kind = {
            ".mp3": "audio",
            ".mp4": "video",
        }.get(extension, "document")
            
        # Create File record
        db_file = File(
            storage_key=file_path,
            original_filename=file_name,
            content_type=file.content_type or "application/octet-stream",
            size_bytes=len(file_bytes),
            file_kind=file_kind,
            company_id=company_id,
            created_by=created_by
        )
        db.add(db_file)
        await db.flush() # generate db_file.id
        
        # Create Knowledge record
        knowledge = Knowledge(
            source_id=db_file.id,
            source_type=SourceType.FILE,
            name=file_name,
            company_id=company_id,
            storage_url=file_path,
            status=KnowledgeStatus.PENDING
        )
        db.add(knowledge)
        await db.commit()
        await db.refresh(knowledge)
        
        # Dispatch Celery task
        if process_mode == "multimodal" and extension == ".mp4":
            from rag_pipeline.tasks import process_multimodal_video_knowledge
            process_multimodal_video_knowledge.delay(str(knowledge.id))
        else:
            from rag_pipeline.tasks import process_file_knowledge
            process_file_knowledge.delay(str(knowledge.id))
        
        return knowledge

    async def create_url(
        self,
        url: str,
        update_frequency: int | None,
        company_id: UUID | None,
        db: AsyncSession
    ) -> Knowledge:
        """Creates WebUrl + Knowledge records, and dispatches Celery task."""
        # Create WebUrl record
        db_url = WebUrl(
            url=url,
            update_frequency=update_frequency
        )
        db.add(db_url)
        await db.flush()
        
        # Create Knowledge record
        knowledge = Knowledge(
            source_id=db_url.id,
            source_type=SourceType.URL,
            name=url,
            company_id=company_id,
            status=KnowledgeStatus.PENDING
        )
        db.add(knowledge)
        await db.commit()
        await db.refresh(knowledge)
        
        # Dispatch Celery task
        from rag_pipeline.tasks import process_url_knowledge
        process_url_knowledge.delay(str(knowledge.id))
        
        return knowledge

    async def create_faq(
        self,
        question: str,
        answer: str,
        company_id: UUID | None,
        db: AsyncSession
    ) -> Knowledge:
        """Creates Faq + Knowledge records, and dispatches Celery task."""
        # Create Faq record
        db_faq = Faq(
            question=question,
            answer=answer
        )
        db.add(db_faq)
        await db.flush()
        
        # Create Knowledge record
        knowledge = Knowledge(
            source_id=db_faq.id,
            source_type=SourceType.FAQ,
            name=question,
            company_id=company_id,
            status=KnowledgeStatus.PENDING
        )
        db.add(knowledge)
        await db.commit()
        await db.refresh(knowledge)
        
        # Dispatch Celery task
        from rag_pipeline.tasks import process_faq_knowledge
        process_faq_knowledge.delay(str(knowledge.id))
        
        return knowledge

    async def create_article(
        self,
        title: str,
        content: str,
        company_id: UUID | None,
        db: AsyncSession
    ) -> Knowledge:
        """Creates Article + Knowledge records, and dispatches Celery task."""
        # Create Article record
        db_article = Article(
            content=content
        )
        db.add(db_article)
        await db.flush()
        
        # Create Knowledge record
        knowledge = Knowledge(
            source_id=db_article.id,
            source_type=SourceType.ARTICLE,
            name=title,
            company_id=company_id,
            status=KnowledgeStatus.PENDING
        )
        db.add(knowledge)
        await db.commit()
        await db.refresh(knowledge)
        
        # Dispatch Celery task
        from rag_pipeline.tasks import process_article_knowledge
        process_article_knowledge.delay(str(knowledge.id))
        
        return knowledge

    async def list_knowledges(
        self,
        db: AsyncSession,
        limit: int = 20,
        offset: int = 0,
        source_type: SourceType | None = None,
        status: KnowledgeStatus | None = None
    ) -> tuple[list[Knowledge], int]:
        """List active knowledges with optional filtering and returns total count."""
        stmt = select(Knowledge).where(Knowledge.is_deleted == False)
        
        if source_type:
            stmt = stmt.where(Knowledge.source_type == source_type)
        if status:
            stmt = stmt.where(Knowledge.status == status)
            
        # Total count query
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_res = await db.execute(count_stmt)
        total = count_res.scalar() or 0
        
        # Paginated query
        stmt = stmt.order_by(Knowledge.created_at.desc()).limit(limit).offset(offset)
        res = await db.execute(stmt)
        items = list(res.scalars().all())
        
        return items, total

    async def get_knowledge_details(self, knowledge_id: UUID, db: AsyncSession) -> dict | None:
        """Retrieves detailed knowledge metadata and child/parent chunk counts using explicit joins/queries."""
        stmt = select(Knowledge).where(Knowledge.id == knowledge_id, Knowledge.is_deleted == False)
        res = await db.execute(stmt)
        knowledge = res.scalar_one_or_none()
        
        if not knowledge:
            return None
            
        # Get counts
        p_stmt = select(func.count(ParentChunk.id)).where(ParentChunk.knowledge_id == knowledge_id)
        p_res = await db.execute(p_stmt)
        parent_count = p_res.scalar() or 0
        
        c_stmt = select(func.count(ChildChunk.id)).join(
            ParentChunk, ChildChunk.parent_chunk_id == ParentChunk.id
        ).where(ParentChunk.knowledge_id == knowledge_id)
        c_res = await db.execute(c_stmt)
        child_count = c_res.scalar() or 0
        
        # Get source detail explicitly
        source_detail = None
        if knowledge.source_type == SourceType.FILE:
            s_stmt = select(File).where(File.id == knowledge.source_id, File.is_deleted == False)
            source_detail = (await db.execute(s_stmt)).scalar_one_or_none()
        elif knowledge.source_type == SourceType.URL:
            s_stmt = select(WebUrl).where(WebUrl.id == knowledge.source_id, WebUrl.is_deleted == False)
            source_detail = (await db.execute(s_stmt)).scalar_one_or_none()
        elif knowledge.source_type == SourceType.FAQ:
            s_stmt = select(Faq).where(Faq.id == knowledge.source_id, Faq.is_deleted == False)
            source_detail = (await db.execute(s_stmt)).scalar_one_or_none()
        elif knowledge.source_type == SourceType.ARTICLE:
            s_stmt = select(Article).where(Article.id == knowledge.source_id, Article.is_deleted == False)
            source_detail = (await db.execute(s_stmt)).scalar_one_or_none()
            
        # Get costs
        cost_stmt = select(KnowledgeCost).where(KnowledgeCost.knowledge_id == knowledge_id)
        costs = list((await db.execute(cost_stmt)).scalars().all())
        
        return {
            "knowledge": knowledge,
            "parent_chunk_count": parent_count,
            "child_chunk_count": child_count,
            "source_detail": source_detail,
            "costs": costs
        }

    async def delete_knowledge(self, knowledge_id: UUID, db: AsyncSession):
        """Soft deletes Knowledge and corresponding Source. Hard deletes associated Chunks."""
        stmt = select(Knowledge).where(Knowledge.id == knowledge_id, Knowledge.is_deleted == False)
        res = await db.execute(stmt)
        knowledge = res.scalar_one_or_none()
        
        if not knowledge:
            raise ValueError("Không tìm thấy tri thức hoặc tri thức đã bị xóa")
            
        # Soft delete Knowledge
        knowledge.is_deleted = True
        
        # Soft delete source table
        if knowledge.source_type == SourceType.FILE:
            await db.execute(update(File).where(File.id == knowledge.source_id).values(is_deleted=True))
            # Delete physical file from disk if it exists
            if knowledge.storage_url and os.path.exists(knowledge.storage_url):
                try:
                    os.remove(knowledge.storage_url)
                except Exception as e:
                    logger.error(f"Error removing physical file: {e}")
        elif knowledge.source_type == SourceType.URL:
            await db.execute(update(WebUrl).where(WebUrl.id == knowledge.source_id).values(is_deleted=True))
        elif knowledge.source_type == SourceType.FAQ:
            await db.execute(update(Faq).where(Faq.id == knowledge.source_id).values(is_deleted=True))
        elif knowledge.source_type == SourceType.ARTICLE:
            await db.execute(update(Article).where(Article.id == knowledge.source_id).values(is_deleted=True))
            
        # Hard delete parent/child chunks to reclaim vector space (will cascade to ChildChunks)
        await db.execute(delete(ParentChunk).where(ParentChunk.knowledge_id == knowledge_id))
        
        await db.commit()

    async def update_faq(self, faq_id: UUID, question: str, answer: str, db: AsyncSession) -> Knowledge:
        """Updates Faq record and triggers reprocessing."""
        # Find Faq
        faq_stmt = select(Faq).where(Faq.id == faq_id, Faq.is_deleted == False)
        faq = (await db.execute(faq_stmt)).scalar_one_or_none()
        if not faq:
            raise ValueError("Không tìm thấy FAQ")
            
        faq.question = question
        faq.answer = answer
        
        # Find Knowledge
        k_stmt = select(Knowledge).where(Knowledge.source_id == faq_id, Knowledge.source_type == SourceType.FAQ, Knowledge.is_deleted == False)
        knowledge = (await db.execute(k_stmt)).scalar_one_or_none()
        if not knowledge:
            raise ValueError("Không tìm thấy record Knowledge cho FAQ")
            
        knowledge.name = question
        knowledge.status = KnowledgeStatus.PENDING
        knowledge.progress = 0
        knowledge.error_message = None
        
        # Clear old chunks before reprocessing (will cascade to ChildChunks)
        await db.execute(delete(ParentChunk).where(ParentChunk.knowledge_id == knowledge.id))
        
        await db.commit()
        await db.refresh(knowledge)
        
        # Dispatch Celery task
        from rag_pipeline.tasks import process_faq_knowledge
        process_faq_knowledge.delay(str(knowledge.id))
        return knowledge

    async def update_article(self, article_id: UUID, title: str, content: str, db: AsyncSession) -> Knowledge:
        """Updates Article record and triggers reprocessing."""
        article_stmt = select(Article).where(Article.id == article_id, Article.is_deleted == False)
        article = (await db.execute(article_stmt)).scalar_one_or_none()
        if not article:
            raise ValueError("Không tìm thấy bài viết")
            
        article.content = content
        
        k_stmt = select(Knowledge).where(Knowledge.source_id == article_id, Knowledge.source_type == SourceType.ARTICLE, Knowledge.is_deleted == False)
        knowledge = (await db.execute(k_stmt)).scalar_one_or_none()
        if not knowledge:
            raise ValueError("Không tìm thấy record Knowledge cho bài viết")
            
        knowledge.name = title
        knowledge.status = KnowledgeStatus.PENDING
        knowledge.progress = 0
        knowledge.error_message = None
        
        await db.execute(delete(ParentChunk).where(ParentChunk.knowledge_id == knowledge.id))
        
        await db.commit()
        await db.refresh(knowledge)
        
        from rag_pipeline.tasks import process_article_knowledge
        process_article_knowledge.delay(str(knowledge.id))
        return knowledge

    async def update_url(self, url_id: UUID, url: str, update_frequency: int | None, db: AsyncSession) -> Knowledge:
        """Updates WebUrl record and triggers reprocessing."""
        url_stmt = select(WebUrl).where(WebUrl.id == url_id, WebUrl.is_deleted == False)
        web_url = (await db.execute(url_stmt)).scalar_one_or_none()
        if not web_url:
            raise ValueError("Không tìm thấy Web URL")
            
        web_url.url = url
        if update_frequency is not None:
            web_url.update_frequency = update_frequency
            
        k_stmt = select(Knowledge).where(Knowledge.source_id == url_id, Knowledge.source_type == SourceType.URL, Knowledge.is_deleted == False)
        knowledge = (await db.execute(k_stmt)).scalar_one_or_none()
        if not knowledge:
            raise ValueError("Không tìm thấy record Knowledge cho Web URL")
            
        knowledge.name = url
        knowledge.status = KnowledgeStatus.PENDING
        knowledge.progress = 0
        knowledge.error_message = None
        
        await db.execute(delete(ParentChunk).where(ParentChunk.knowledge_id == knowledge.id))
        
        await db.commit()
        await db.refresh(knowledge)
        
        from rag_pipeline.tasks import process_url_knowledge
        process_url_knowledge.delay(str(knowledge.id))
        return knowledge

    async def reprocess_knowledge(self, knowledge_id: UUID, db: AsyncSession) -> Knowledge:
        """Re-dispatches Celery task for the knowledge record."""
        stmt = select(Knowledge).where(Knowledge.id == knowledge_id, Knowledge.is_deleted == False)
        res = await db.execute(stmt)
        knowledge = res.scalar_one_or_none()
        
        if not knowledge:
            raise ValueError("Không tìm thấy tri thức")
            
        knowledge.status = KnowledgeStatus.PENDING
        knowledge.progress = 0
        knowledge.error_message = None
        
        # Clear old chunks before reprocessing
        await db.execute(delete(ParentChunk).where(ParentChunk.knowledge_id == knowledge_id))
        
        await db.commit()
        await db.refresh(knowledge)
        
        from rag_pipeline.tasks import (
            process_file_knowledge, process_url_knowledge,
            process_faq_knowledge, process_article_knowledge
        )
        if knowledge.source_type == SourceType.FILE:
            process_file_knowledge.delay(str(knowledge.id))
        elif knowledge.source_type == SourceType.URL:
            process_url_knowledge.delay(str(knowledge.id))
        elif knowledge.source_type == SourceType.FAQ:
            process_faq_knowledge.delay(str(knowledge.id))
        elif knowledge.source_type == SourceType.ARTICLE:
            process_article_knowledge.delay(str(knowledge.id))
            
        return knowledge

    async def get_knowledge_chunks(self, knowledge_id: UUID, db: AsyncSession) -> list[dict]:
        """Retrieves parent and child chunks for a given knowledge ID."""
        # Query parent chunks
        stmt = select(ParentChunk).where(
            ParentChunk.knowledge_id == knowledge_id
        ).order_by(ParentChunk.chunk_index)
        res = await db.execute(stmt)
        parents = res.scalars().all()
        
        chunks_data = []
        for p in parents:
            # Query child chunks for this parent
            c_stmt = select(
                ChildChunk.id,
                ChildChunk.chunk_index,
                ChildChunk.content,
                ChildChunk.token_count,
                ChildChunk.embedding_cost
            ).where(
                ChildChunk.parent_chunk_id == p.id
            ).order_by(ChildChunk.chunk_index)
            
            c_res = await db.execute(c_stmt)
            children = c_res.all()
            
            chunks_data.append({
                "id": p.id,
                "chunk_index": p.chunk_index,
                "content": p.content,
                "metadata": p.metadata_,
                "child_chunks": [
                    {
                        "id": c.id,
                        "chunk_index": c.chunk_index,
                        "content": c.content,
                        "token_count": c.token_count,
                        "embedding_cost": float(c.embedding_cost) if c.embedding_cost is not None else 0.0
                    }
                    for c in children
                ]
            })
            
        return chunks_data

