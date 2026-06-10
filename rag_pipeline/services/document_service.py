import os
import hashlib
import asyncio
import logging
from uuid import UUID
from fastapi import UploadFile
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config import settings
from shared.database import async_session_factory
from rag_pipeline.models import Document, ParentChunk, ChildChunk, DocumentStatus, DocumentType
from rag_pipeline.processors import TXTProcessor, DOCXProcessor, PDFProcessor, TabularProcessor
from rag_pipeline.services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)

# Map document types to processors
PROCESSORS = {
    DocumentType.TXT: TXTProcessor(),
    DocumentType.DOCX: DOCXProcessor(),
    DocumentType.PDF: PDFProcessor(),
    DocumentType.CSV: TabularProcessor(),
    DocumentType.XLSX: TabularProcessor(),
}

def detect_document_type(file_name: str) -> DocumentType:
    _, ext = os.path.splitext(file_name.lower())
    if ext == ".txt":
        return DocumentType.TXT
    elif ext == ".docx":
        return DocumentType.DOCX
    elif ext == ".pdf":
        return DocumentType.PDF
    elif ext == ".csv":
        return DocumentType.CSV
    elif ext == ".xlsx":
        return DocumentType.XLSX
    else:
        # Check other enums
        for dtype in DocumentType:
            if ext[1:].upper() == dtype.value:
                return dtype
        return DocumentType.OTHER

class DocumentService:
    def __init__(self):
        self.embedding_service = EmbeddingService()

    async def upload_and_process(self, file: UploadFile, db: AsyncSession) -> Document:
        """
        Saves uploaded file, performs deduplication checking via SHA-256,
        creates DB document record, and triggers background parsing & indexing.
        """
        # Read file bytes to calculate hash
        file_bytes = await file.read()
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        
        # Check duplicate
        stmt = select(Document).where(Document.file_hash == file_hash)
        result = await db.execute(stmt)
        existing_doc = result.scalar_one_or_none()
        if existing_doc:
            raise ValueError(f"Tài liệu đã tồn tại trong hệ thống (Duplicate Hash: {file_hash})")
            
        # Save file to upload directory
        file_name = file.filename
        file_type = detect_document_type(file_name)
        
        # Create a unique filename on disk
        unique_file_name = f"{file_hash}_{file_name}"
        file_path = os.path.join(settings.UPLOAD_DIR, unique_file_name)
        
        with open(file_path, "wb") as f:
            f.write(file_bytes)
            
        # Create document DB entry
        db_doc = Document(
            title=file_name,
            file_type=file_type,
            file_hash=file_hash,
            storage_url=file_path,
            status=DocumentStatus.PENDING
        )
        
        db.add(db_doc)
        await db.commit()
        await db.refresh(db_doc)
        
        # Trigger background processing task
        asyncio.create_task(self.process_document_background(db_doc.id, file_path))
        
        return db_doc

    async def process_document_background(self, doc_id: UUID, file_path: str):
        """Background task wrapper that opens its own database session."""
        async with async_session_factory() as db:
            try:
                await self.process_document(doc_id, file_path, db)
            except Exception as e:
                logger.exception(f"Error processing document {doc_id} in background: {e}")

    async def process_document(self, doc_id: UUID, file_path: str, db: AsyncSession):
        """Processes document: extracts text, splits chunks, generates embeddings, and saves to DB."""
        import time
        start_time = time.time()
        
        # 1. Fetch document from DB
        stmt = select(Document).where(Document.id == doc_id)
        result = await db.execute(stmt)
        db_doc = result.scalar_one_or_none()
        
        if not db_doc:
            logger.error(f"[Ingestion] Document {doc_id} not found in database.")
            return
            
        logger.info(f"[Ingestion] Starting processing for document ID: {doc_id}, title: '{db_doc.title}', type: {db_doc.file_type}")
        
        # Update status to PROCESSING
        db_doc.status = DocumentStatus.PROCESSING
        await db.commit()
        
        try:
            # 2. Select appropriate processor
            processor = PROCESSORS.get(db_doc.file_type)
            if not processor:
                raise ValueError(f"Định dạng file {db_doc.file_type} không được hỗ trợ xử lý.")
                
            # 3. Extract text
            logger.info(f"[Ingestion] Step 1/5: Extracting text content from {file_path} using {processor.__class__.__name__}")
            extract_start = time.time()
            content = await processor.extract_text(file_path)
            logger.info(f"[Ingestion] Step 1/5: Extraction complete in {time.time() - extract_start:.2f}s. Total characters: {len(content)}")
            
            # 4. Create Parent Chunks
            logger.info(f"[Ingestion] Step 2/5: Creating parent chunks (Max tokens: {settings.MAX_PARENT_TOKENS})...")
            chunk_start = time.time()
            parent_chunks_data = await processor.create_parent_chunks(content, db_doc.title)
            logger.info(f"[Ingestion] Step 2/5: Created {len(parent_chunks_data)} parent chunks in {time.time() - chunk_start:.2f}s.")
            
            # Temporary storage to map child texts to parents
            child_rows_to_insert = []
            
            # Save parent chunks first
            logger.info(f"[Ingestion] Step 3/5: Splitting parents into child chunks...")
            split_start = time.time()
            for p_idx, p_data in enumerate(parent_chunks_data):
                p_chunk_db = ParentChunk(
                    document_id=doc_id,
                    content=p_data.content,
                    chunk_index=p_data.chunk_index,
                    metadata_=p_data.metadata
                )
                db.add(p_chunk_db)
                await db.flush() # Flushes to DB to generate p_chunk_db.id without committing
                
                # 5. Create Child Chunks
                # Check if child chunks are already pre-generated (e.g. for CSV/XLSX)
                if "child_chunks" in p_data.metadata:
                    child_contents = p_data.metadata["child_chunks"]
                    # Remove the large helper key from metadata to avoid DB bloat
                    del p_chunk_db.metadata_["child_chunks"]
                    
                    for c_idx, child_content in enumerate(child_contents):
                        child_rows_to_insert.append((p_chunk_db.id, child_content, c_idx))
                else:
                    # Dynamic split (for TXT, DOCX, PDF)
                    child_chunks_data = await processor.create_child_chunks(p_data.content)
                    for c_data in child_chunks_data:
                        child_rows_to_insert.append((p_chunk_db.id, c_data.content, c_data.chunk_index))
                        
            logger.info(f"[Ingestion] Step 3/5: Created {len(child_rows_to_insert)} child chunks in {time.time() - split_start:.2f}s.")
            
            # 6. Batch generate embeddings for all child chunks
            total_tokens = 0
            total_cost = 0.0
            
            if child_rows_to_insert:
                logger.info(f"[Ingestion] Step 4/5: Requesting batch embeddings for {len(child_rows_to_insert)} chunks from OpenAI...")
                embed_start = time.time()
                texts = [row[1] for row in child_rows_to_insert]
                embeddings = await self.embedding_service.embed_texts(texts)
                logger.info(f"[Ingestion] Step 4/5: Batch embeddings received in {time.time() - embed_start:.2f}s.")
                
                # 7. Insert Child Chunks
                logger.info(f"[Ingestion] Step 5/5: Saving parent and child chunks (calculating token counts and costs)...")
                save_start = time.time()
                # Price per token for text-embedding-3-small is $0.00000002 ($0.02 per 1M tokens)
                PRICE_PER_TOKEN = 0.00000002
                
                for i, (parent_id, content, chunk_index) in enumerate(child_rows_to_insert):
                    tokens = processor.count_tokens(content)
                    cost = tokens * PRICE_PER_TOKEN
                    total_tokens += tokens
                    total_cost += cost
                    
                    c_chunk_db = ChildChunk(
                        parent_chunk_id=parent_id,
                        content=content,
                        embedding=embeddings[i],
                        chunk_index=chunk_index,
                        token_count=tokens,
                        embedding_cost=cost
                    )
                    db.add(c_chunk_db)
                logger.info(f"[Ingestion] Step 5/5: Child chunks initialized in {time.time() - save_start:.2f}s.")
            
            # 8. Complete document status
            db_doc.status = DocumentStatus.COMPLETED
            db_doc.error_message = None
            await db.commit()
            elapsed_time = time.time() - start_time
            logger.info(f"[✓] [Ingestion] Successfully processed and indexed document '{db_doc.title}' (ID: {doc_id}) in {elapsed_time:.2f}s | Total Chunks: {len(child_rows_to_insert)} | Total Tokens: {total_tokens} | Total Cost: ${total_cost:.10f}")
            
        except Exception as e:
            # On error: rollback, log error and set document to FAILED
            await db.rollback()
            elapsed_time = time.time() - start_time
            logger.exception(f"[❌] [Ingestion] Failed to process document '{db_doc.title}' (ID: {doc_id}) after {elapsed_time:.2f}s: {str(e)}")
            
            # Refresh doc object to bind to current session state
            stmt = select(Document).where(Document.id == doc_id)
            result = await db.execute(stmt)
            db_doc = result.scalar_one()
            
            db_doc.status = DocumentStatus.FAILED
            db_doc.error_message = str(e)
            await db.commit()

    async def delete_document(self, doc_id: UUID, db: AsyncSession):
        """Deletes a document from the database (cascade deletes chunks) and physical disk."""
        stmt = select(Document).where(Document.id == doc_id)
        result = await db.execute(stmt)
        doc = result.scalar_one_or_none()
        
        if not doc:
            raise ValueError(f"Tài liệu ID {doc_id} không tồn tại")
            
        # Delete file on disk
        if doc.storage_url and os.path.exists(doc.storage_url):
            try:
                os.remove(doc.storage_url)
            except Exception as e:
                logger.error(f"Error removing file {doc.storage_url} from disk: {e}")
                
        # Delete from DB
        await db.delete(doc)
        await db.commit()

    async def list_documents(self, db: AsyncSession, limit: int = 20, offset: int = 0) -> list[Document]:
        """List all documents in the database."""
        stmt = select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_document_details(self, doc_id: UUID, db: AsyncSession) -> dict:
        """Get detailed document information including chunk counts."""
        stmt = select(Document).where(Document.id == doc_id)
        result = await db.execute(stmt)
        doc = result.scalar_one_or_none()
        
        if not doc:
            return None

        # Count parent chunks
        p_stmt = select(func.count(ParentChunk.id)).where(ParentChunk.document_id == doc_id)
        p_result = await db.execute(p_stmt)
        parent_count = p_result.scalar() or 0

        # Count child chunks
        c_stmt = (
            select(func.count(ChildChunk.id))
            .join(ParentChunk, ChildChunk.parent_chunk_id == ParentChunk.id)
            .where(ParentChunk.document_id == doc_id)
        )
        c_result = await db.execute(c_stmt)
        child_count = c_result.scalar() or 0

        return {
            "doc": doc,
            "parent_chunk_count": parent_count,
            "child_chunk_count": child_count
        }

    async def get_document_status(self, doc_id: UUID, db: AsyncSession) -> Document:
        """Get document by ID to check its processing status."""
        stmt = select(Document).where(Document.id == doc_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def reprocess_document(self, doc_id: UUID, db: AsyncSession) -> Document:
        """Re-trigger background processing for a failed or pending document."""
        stmt = select(Document).where(Document.id == doc_id)
        result = await db.execute(stmt)
        doc = result.scalar_one_or_none()
        
        if not doc:
            raise ValueError("Không tìm thấy tài liệu")
            
        if not doc.storage_url or not os.path.exists(doc.storage_url):
            raise ValueError("File vật lý không còn tồn tại trên disk.")
            
        # Reset status
        doc.status = DocumentStatus.PENDING
        doc.error_message = None
        await db.commit()
        await db.refresh(doc)
        
        # Trigger background task
        asyncio.create_task(self.process_document_background(doc.id, doc.storage_url))
        
        return doc
