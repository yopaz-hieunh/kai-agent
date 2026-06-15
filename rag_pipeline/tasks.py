import os
import cv2
import base64
import asyncio
import logging
from celery.exceptions import MaxRetriesExceededError
from sqlalchemy import select
from rag_pipeline.celery_app import celery_app
from shared.database import SyncSessionLocal
from rag_pipeline.models import (
    Knowledge, File, WebUrl, Faq, Article,
    ParentChunk, ChildChunk, KnowledgeCost, KnowledgeStatus, SourceType
)
from rag_pipeline.processors import (
    TXTProcessor, DOCXProcessor, PDFProcessor, TabularProcessor, URLProcessor, MediaProcessor
)
from rag_pipeline.services.embedding_service import EmbeddingService
from shared.config import settings

logger = logging.getLogger(__name__)

# Price per token for text-embedding-3-small is $0.00000002 ($0.02 per 1M tokens)
PRICE_PER_TOKEN = 0.00000002


def detect_file_processor(filename: str):
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".txt":
        return TXTProcessor()
    elif ext == ".docx":
        return DOCXProcessor()
    elif ext == ".pdf":
        return PDFProcessor()
    elif ext in [".csv", ".xlsx"]:
        return TabularProcessor()
    elif ext in [".mp3", ".mp4"]:
        return MediaProcessor()
    else:
        raise ValueError(f"Định dạng file không được hỗ trợ: {ext}")


def save_chunks_and_costs(db, knowledge_id: str, parent_chunks_data, child_rows, embeddings, processor):
    total_tokens = 0
    total_cost = 0.0

    # Save parents first
    for p_data in parent_chunks_data:
        parent_db = ParentChunk(
            knowledge_id=knowledge_id,
            content=p_data.content,
            chunk_index=p_data.chunk_index,
            metadata_=p_data.metadata
        )
        db.add(parent_db)
        db.flush()  # get ID

        # Filter child rows belonging to this parent index
        p_idx = p_data.chunk_index
        matching_children = [item for item in child_rows if item[0] == p_idx]

        for p_index_in_list, (_, content, chunk_index, global_idx) in enumerate(matching_children):
            tokens = processor.count_tokens(content)
            cost = tokens * PRICE_PER_TOKEN
            total_tokens += tokens
            total_cost += cost

            child_db = ChildChunk(
                parent_chunk_id=parent_db.id,
                content=content,
                embedding=embeddings[global_idx],
                chunk_index=chunk_index,
                token_count=tokens,
                embedding_cost=cost
            )
            db.add(child_db)

    # Add embedding cost to KnowledgeCost
    if total_cost > 0:
        cost_rec = KnowledgeCost(
            knowledge_id=knowledge_id,
            cost_type="embedding",
            amount=total_cost,
            token_count=total_tokens,
            details={"model": settings.EMBEDDING_MODEL}
        )
        db.add(cost_rec)

    # Add transcription cost to KnowledgeCost if available on processor
    if hasattr(processor, "transcription_cost") and processor.transcription_cost > 0:
        trans_cost_rec = KnowledgeCost(
            knowledge_id=knowledge_id,
            cost_type="transcription",
            amount=processor.transcription_cost,
            token_count=None,
            details={
                "model": settings.TRANSCRIPTION_MODEL,
                "duration_seconds": getattr(processor, "transcription_duration", 0.0)
            }
        )
        db.add(trans_cost_rec)

    return total_tokens, total_cost


@celery_app.task(
    bind=True,
    name="rag_pipeline.tasks.process_file_knowledge",
    max_retries=3,
    default_retry_delay=5
)
def process_file_knowledge(self, knowledge_id: str):
    logger.info(f"[Celery] Processing File Knowledge: {knowledge_id}")
    embedding_service = EmbeddingService()

    with SyncSessionLocal() as db:
        # Fetch knowledge
        knowledge = db.query(Knowledge).filter(
            Knowledge.id == knowledge_id, Knowledge.is_deleted == False).first()
        if not knowledge:
            logger.error(
                f"[Celery] Knowledge {knowledge_id} not found or is deleted.")
            return

        # Fetch file
        file_rec = db.query(File).filter(
            File.id == knowledge.source_id, File.is_deleted == False).first()
        if not file_rec:
            logger.error(
                f"[Celery] Source File {knowledge.source_id} not found.")
            knowledge.status = KnowledgeStatus.FAILED
            knowledge.error_message = "Source file record not found"
            db.commit()
            return

        knowledge.status = KnowledgeStatus.PROCESSING
        knowledge.progress = 10
        db.commit()

        try:
            processor = detect_file_processor(file_rec.original_filename)
            file_path = file_rec.storage_key

            # Step 1: Extract text
            knowledge.progress = 20
            db.commit()
            content = asyncio.run(processor.extract_text(file_path))

            # Step 2: Create parent chunks
            knowledge.progress = 40
            db.commit()
            parent_chunks_data = asyncio.run(
                processor.create_parent_chunks(content, file_rec.original_filename))

            # Step 3: Split into child chunks
            knowledge.progress = 60
            db.commit()
            # (parent_chunk_idx, content, child_chunk_idx, global_idx)
            child_rows = []
            global_idx = 0

            for p_data in parent_chunks_data:
                # Excel/CSV pre-generated chunks handling
                if "child_chunks" in p_data.metadata:
                    child_contents = p_data.metadata["child_chunks"]
                    del p_data.metadata["child_chunks"]  # avoid db bloat
                    for c_idx, child_content in enumerate(child_contents):
                        child_rows.append(
                            (p_data.chunk_index, child_content, c_idx, global_idx))
                        global_idx += 1
                else:
                    child_chunks_data = asyncio.run(
                        processor.create_child_chunks(p_data.content))
                    for c_data in child_chunks_data:
                        child_rows.append(
                            (p_data.chunk_index, c_data.content, c_data.chunk_index, global_idx))
                        global_idx += 1

            # Step 4: Batch embed child chunks
            knowledge.progress = 80
            db.commit()
            embeddings = []
            if child_rows:
                texts = [row[1] for row in child_rows]
                embeddings = asyncio.run(embedding_service.embed_texts(texts))

            # Step 5: Save parent / child chunks and cost
            total_tokens, total_cost = save_chunks_and_costs(
                db=db,
                knowledge_id=knowledge.id,
                parent_chunks_data=parent_chunks_data,
                child_rows=child_rows,
                embeddings=embeddings,
                processor=processor
            )

            knowledge.status = KnowledgeStatus.COMPLETED
            knowledge.progress = 100
            knowledge.error_message = None
            db.commit()
            logger.info(
                f"[Celery] File Knowledge processing successful. Chunks: {len(child_rows)}, Cost: {total_cost}")

        except Exception as e:
            db.rollback()
            logger.exception(
                f"[Celery] Error processing File Knowledge {knowledge_id}: {e}")
            if self.request.retries >= self.max_retries:
                knowledge.status = KnowledgeStatus.FAILED
                knowledge.error_message = str(e)
                db.commit()
                raise e
            else:
                raise self.retry(exc=e)


@celery_app.task(
    bind=True,
    name="rag_pipeline.tasks.process_url_knowledge",
    max_retries=3,
    default_retry_delay=5
)
def process_url_knowledge(self, knowledge_id: str):
    logger.info(f"[Celery] Processing URL Knowledge: {knowledge_id}")
    embedding_service = EmbeddingService()

    with SyncSessionLocal() as db:
        knowledge = db.query(Knowledge).filter(
            Knowledge.id == knowledge_id, Knowledge.is_deleted == False).first()
        if not knowledge:
            return

        web_url = db.query(WebUrl).filter(
            WebUrl.id == knowledge.source_id, WebUrl.is_deleted == False).first()
        if not web_url:
            knowledge.status = KnowledgeStatus.FAILED
            knowledge.error_message = "Web URL record not found"
            db.commit()
            return

        knowledge.status = KnowledgeStatus.PROCESSING
        knowledge.progress = 10
        db.commit()

        try:
            processor = URLProcessor()

            # Step 1: Scrape URL
            knowledge.progress = 30
            db.commit()
            content = asyncio.run(processor.scrape_url(web_url.url))

            # Step 2: Create parent chunks
            knowledge.progress = 50
            db.commit()
            parent_chunks_data = asyncio.run(
                processor.create_parent_chunks(content, web_url.url))

            # Step 3: Split into child chunks
            knowledge.progress = 70
            db.commit()
            child_rows = []
            global_idx = 0
            for p_data in parent_chunks_data:
                child_chunks_data = asyncio.run(
                    processor.create_child_chunks(p_data.content))
                for c_data in child_chunks_data:
                    child_rows.append(
                        (p_data.chunk_index, c_data.content, c_data.chunk_index, global_idx))
                    global_idx += 1

            # Step 4: Batch embed child chunks
            knowledge.progress = 85
            db.commit()
            embeddings = []
            if child_rows:
                texts = [row[1] for row in child_rows]
                embeddings = asyncio.run(embedding_service.embed_texts(texts))

            # Step 5: Save parent / child chunks and cost
            total_tokens, total_cost = save_chunks_and_costs(
                db=db,
                knowledge_id=knowledge.id,
                parent_chunks_data=parent_chunks_data,
                child_rows=child_rows,
                embeddings=embeddings,
                processor=processor
            )

            knowledge.status = KnowledgeStatus.COMPLETED
            knowledge.progress = 100
            knowledge.error_message = None
            db.commit()
            logger.info(
                f"[Celery] URL Knowledge processing successful. Chunks: {len(child_rows)}")

        except Exception as e:
            db.rollback()
            logger.exception(
                f"[Celery] Error processing URL Knowledge {knowledge_id}: {e}")
            if self.request.retries >= self.max_retries:
                knowledge.status = KnowledgeStatus.FAILED
                knowledge.error_message = str(e)
                db.commit()
                raise e
            else:
                raise self.retry(exc=e)


@celery_app.task(
    bind=True,
    name="rag_pipeline.tasks.process_faq_knowledge",
    max_retries=3,
    default_retry_delay=5
)
def process_faq_knowledge(self, knowledge_id: str):
    logger.info(f"[Celery] Processing FAQ Knowledge: {knowledge_id}")
    embedding_service = EmbeddingService()

    with SyncSessionLocal() as db:
        knowledge = db.query(Knowledge).filter(
            Knowledge.id == knowledge_id, Knowledge.is_deleted == False).first()
        if not knowledge:
            return

        faq = db.query(Faq).filter(Faq.id == knowledge.source_id,
                                   Faq.is_deleted == False).first()
        if not faq:
            knowledge.status = KnowledgeStatus.FAILED
            knowledge.error_message = "FAQ record not found"
            db.commit()
            return

        knowledge.status = KnowledgeStatus.PROCESSING
        knowledge.progress = 10
        db.commit()

        try:
            processor = TXTProcessor()
            question_text = faq.question
            combined_text = f"Question: {faq.question}\n\nAnswer: {faq.answer}"

            # Step 1: Generate embedding for question
            knowledge.progress = 40
            db.commit()
            embeddings = asyncio.run(embedding_service.embed_texts([question_text]))
            if not embeddings:
                raise RuntimeError("Failed to generate embedding for FAQ question")
            question_vector = embeddings[0]

            # Save to faq.question_embedding
            faq.question_embedding = question_vector
            db.flush()

            # Step 2: Create Parent Chunk
            knowledge.progress = 60
            db.commit()
            parent_db = ParentChunk(
                knowledge_id=knowledge.id,
                content=combined_text,
                chunk_index=0,
                metadata_={"source": f"FAQ: {faq.question[:50]}", "type": "faq"}
            )
            db.add(parent_db)
            db.flush()

            # Step 3: Create Child Chunk
            knowledge.progress = 80
            db.commit()
            tokens = processor.count_tokens(question_text)
            cost = tokens * PRICE_PER_TOKEN

            child_db = ChildChunk(
                parent_chunk_id=parent_db.id,
                content=question_text,
                embedding=question_vector,
                chunk_index=0,
                token_count=tokens,
                embedding_cost=cost
            )
            db.add(child_db)

            # Add embedding cost to KnowledgeCost
            cost_rec = KnowledgeCost(
                knowledge_id=knowledge.id,
                cost_type="embedding",
                amount=cost,
                token_count=tokens,
                details={"model": settings.EMBEDDING_MODEL}
            )
            db.add(cost_rec)

            knowledge.status = KnowledgeStatus.COMPLETED
            knowledge.progress = 100
            knowledge.error_message = None
            db.commit()
            logger.info(
                f"[Celery] FAQ Knowledge processing successful. Question embedded and saved.")

        except Exception as e:
            db.rollback()
            logger.exception(
                f"[Celery] Error processing FAQ Knowledge {knowledge_id}: {e}")
            if self.request.retries >= self.max_retries:
                knowledge.status = KnowledgeStatus.FAILED
                knowledge.error_message = str(e)
                db.commit()
                raise e
            else:
                raise self.retry(exc=e)


@celery_app.task(
    bind=True,
    name="rag_pipeline.tasks.process_article_knowledge",
    max_retries=3,
    default_retry_delay=5
)
def process_article_knowledge(self, knowledge_id: str):
    logger.info(f"[Celery] Processing Article Knowledge: {knowledge_id}")
    embedding_service = EmbeddingService()

    with SyncSessionLocal() as db:
        knowledge = db.query(Knowledge).filter(
            Knowledge.id == knowledge_id, Knowledge.is_deleted == False).first()
        if not knowledge:
            return

        article = db.query(Article).filter(
            Article.id == knowledge.source_id, Article.is_deleted == False).first()
        if not article:
            knowledge.status = KnowledgeStatus.FAILED
            knowledge.error_message = "Article record not found"
            db.commit()
            return

        knowledge.status = KnowledgeStatus.PROCESSING
        knowledge.progress = 10
        db.commit()

        try:
            # Article processed as plain text
            processor = TXTProcessor()
            content = article.content

            # Step 1: Create parent chunks
            knowledge.progress = 40
            db.commit()
            parent_chunks_data = asyncio.run(
                processor.create_parent_chunks(content, knowledge.name))

            # Step 2: Split into child chunks
            knowledge.progress = 70
            db.commit()
            child_rows = []
            global_idx = 0
            for p_data in parent_chunks_data:
                child_chunks_data = asyncio.run(
                    processor.create_child_chunks(p_data.content))
                for c_data in child_chunks_data:
                    child_rows.append(
                        (p_data.chunk_index, c_data.content, c_data.chunk_index, global_idx))
                    global_idx += 1

            # Step 3: Batch embed child chunks
            knowledge.progress = 85
            db.commit()
            embeddings = []
            if child_rows:
                texts = [row[1] for row in child_rows]
                embeddings = asyncio.run(embedding_service.embed_texts(texts))

            # Step 4: Save parent / child chunks and cost
            total_tokens, total_cost = save_chunks_and_costs(
                db=db,
                knowledge_id=knowledge.id,
                parent_chunks_data=parent_chunks_data,
                child_rows=child_rows,
                embeddings=embeddings,
                processor=processor
            )

            knowledge.status = KnowledgeStatus.COMPLETED
            knowledge.progress = 100
            knowledge.error_message = None
            db.commit()
            logger.info(
                f"[Celery] Article Knowledge processing successful. Chunks: {len(child_rows)}")

        except Exception as e:
            db.rollback()
            logger.exception(
                f"[Celery] Error processing Article Knowledge {knowledge_id}: {e}")
            if self.request.retries >= self.max_retries:
                knowledge.status = KnowledgeStatus.FAILED
                knowledge.error_message = str(e)
                db.commit()
                raise e
            else:
                raise self.retry(exc=e)


def extract_video_frames(video_path: str, max_frames: int = 40) -> list[str]:
    """
    Extract frames from a video using OpenCV.
    Caps the total number of frames at `max_frames` to prevent payload bloat.
    Returns a list of base64-encoded JPEG image strings.
    """
    logger.info(f"[OpenCV] Extracting frames from {video_path} (max_frames={max_frames})")
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    if fps <= 0 or total_frames <= 0:
        logger.warning(f"[OpenCV] Invalid video metadata: fps={fps}, total_frames={total_frames}")
        cap.release()
        return []
        
    duration_sec = total_frames / fps
    logger.info(f"[OpenCV] Video duration: {duration_sec:.2f}s, fps: {fps}, total frames: {total_frames}")
    
    # Calculate step interval to extract at most max_frames
    interval_sec = max(1.0, duration_sec / max_frames)
    frame_interval = int(fps * interval_sec)
    if frame_interval <= 0:
        frame_interval = 1
        
    frames_base64 = []
    frame_count = 0
    
    while True:
        success, frame = cap.read()
        if not success:
            break
            
        if frame_count % frame_interval == 0:
            # Resize image to maximum 512px on the larger side to save tokens and bandwidth
            h, w = frame.shape[:2]
            max_dim = 512
            if max(h, w) > max_dim:
                scale = max_dim / max(h, w)
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
                
            # Encode to JPEG
            _, buffer = cv2.imencode('.jpg', frame)
            img_b64 = base64.b64encode(buffer).decode('utf-8')
            frames_base64.append(img_b64)
            
            if len(frames_base64) >= max_frames:
                break
                
        frame_count += 1
        
    cap.release()
    logger.info(f"[OpenCV] Successfully extracted {len(frames_base64)} frames.")
    return frames_base64


@celery_app.task(
    bind=True,
    name="rag_pipeline.tasks.process_multimodal_video_knowledge",
    max_retries=3,
    default_retry_delay=5
)
def process_multimodal_video_knowledge(self, knowledge_id: str):
    logger.info(f"[Celery] Processing Multimodal Video Knowledge: {knowledge_id}")
    embedding_service = EmbeddingService()

    with SyncSessionLocal() as db:
        # Fetch knowledge
        knowledge = db.query(Knowledge).filter(
            Knowledge.id == knowledge_id, Knowledge.is_deleted == False).first()
        if not knowledge:
            logger.error(f"[Celery] Knowledge {knowledge_id} not found or is deleted.")
            return

        # Fetch file
        file_rec = db.query(File).filter(
            File.id == knowledge.source_id, File.is_deleted == False).first()
        if not file_rec:
            logger.error(f"[Celery] Source File {knowledge.source_id} not found.")
            knowledge.status = KnowledgeStatus.FAILED
            knowledge.error_message = "Source file record not found"
            db.commit()
            return

        knowledge.status = KnowledgeStatus.PROCESSING
        knowledge.progress = 10
        db.commit()

        try:
            file_path = file_rec.storage_key

            # Step 1: Extract speech transcript (Whisper)
            knowledge.progress = 30
            db.commit()
            
            # Using MediaProcessor to transcribe audio/video
            processor_media = MediaProcessor()
            transcript = asyncio.run(processor_media.extract_text(file_path))

            # Step 2: Extract video frames (OpenCV)
            knowledge.progress = 50
            db.commit()
            
            frames = extract_video_frames(file_path, max_frames=40)

            # Step 3: Run GPT-4o Vision to generate summary markdown
            knowledge.progress = 70
            db.commit()
            
            analysis = ""
            prompt_tokens = 0
            completion_tokens = 0
            llm_cost = 0.0
            if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.startswith("mock") or "your_openai_api_key" in settings.OPENAI_API_KEY.lower():
                logger.warning("[Celery] Mock API Key detected. Generating mock video analysis.")
                analysis = (
                    f"# Phân Tích Video Đa Phương Thức (Mock Video Analysis)\n\n"
                    f"**Video**: {file_rec.original_filename}\n\n"
                    f"## Lời thoại trích xuất (Transcript):\n"
                    f"{transcript}\n\n"
                    f"## Tóm tắt diễn biến hình ảnh chính:\n"
                    f"- *Cảnh 1 (Khởi đầu)*: Hiển thị giao diện hoặc cảnh đầu tiên trong video tương ứng với lời thoại ban đầu.\n"
                    f"- *Cảnh 2 (Diễn biến)*: Các khung hình ghi nhận sự thay đổi slide, hình vẽ hoặc thao tác tương thích với transcript.\n\n"
                    f"*Bài phân tích này được sinh tự động ở chế độ Mock do không có OpenAI API Key chính thức.*"
                )
            else:
                logger.info("[Celery] Sending transcript and frames to GPT-4o Vision API...")
                from openai import OpenAI
                client = OpenAI(api_key=settings.OPENAI_API_KEY)
                
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Dưới đây là lời thoại (transcript) của một video cùng với các khung hình trích xuất từ video đó (theo thứ tự thời gian).\n"
                                    "Hãy phân tích nội dung hình ảnh kết hợp với lời thoại để tạo ra một tài liệu tri thức (Knowledge Document) chi tiết, có cấu trúc rõ ràng dưới dạng Markdown.\n"
                                    "Tài liệu cần tổng hợp các ý chính, diễn biến trong video, các hình ảnh minh họa tương ứng nếu cần miêu tả, và các kết luận quan trọng.\n"
                                    "Chỉ trả về nội dung Markdown hoàn chỉnh, không thêm bất kỳ lời dẫn hay giải thích nào khác.\n\n"
                                    f"Lời thoại video:\n{transcript}"
                                )
                            }
                        ]
                    }
                ]
                
                # Add base64 images as image_url
                for frame in frames:
                    messages[0]["content"].append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{frame}"
                        }
                    })
                    
                response = client.chat.completions.create(
                    model=settings.LLM_MODEL,
                    messages=messages,
                    temperature=0.2
                )
                analysis = response.choices[0].message.content or ""
                logger.info(f"[Celery] {settings.LLM_MODEL} Vision analysis generated successfully.")
                
                usage = getattr(response, "usage", None)
                if usage:
                    prompt_tokens = usage.prompt_tokens
                    completion_tokens = usage.completion_tokens
                    # Biểu phí: $1.25 / 1M input tokens ($0.00000125/token), $10 / 1M output tokens ($0.00001/token)
                    llm_cost = (prompt_tokens * 0.00000125) + (completion_tokens * 0.00001)

            # Step 4: Chunk generated analysis markdown (TXTProcessor)
            knowledge.progress = 85
            db.commit()
            
            processor_txt = TXTProcessor()
            parent_chunks_data = asyncio.run(
                processor_txt.create_parent_chunks(analysis, file_rec.original_filename)
            )

            child_rows = []
            global_idx = 0
            for p_data in parent_chunks_data:
                # Flag as multimodal analysis chunk
                p_data.metadata["type"] = "multimodal_video"
                
                child_chunks_data = asyncio.run(
                    processor_txt.create_child_chunks(p_data.content)
                )
                for c_data in child_chunks_data:
                    child_rows.append(
                        (p_data.chunk_index, c_data.content, c_data.chunk_index, global_idx)
                    )
                    global_idx += 1

            # Step 5: Embed child chunks and save
            embeddings = []
            if child_rows:
                texts = [row[1] for row in child_rows]
                embeddings = asyncio.run(embedding_service.embed_texts(texts))

            total_tokens, total_cost = save_chunks_and_costs(
                db=db,
                knowledge_id=knowledge.id,
                parent_chunks_data=parent_chunks_data,
                child_rows=child_rows,
                embeddings=embeddings,
                processor=processor_txt
            )

            # Add transcription cost to KnowledgeCost if available on processor_media
            if hasattr(processor_media, "transcription_cost") and processor_media.transcription_cost > 0:
                trans_cost_rec = KnowledgeCost(
                    knowledge_id=knowledge.id,
                    cost_type="transcription",
                    amount=processor_media.transcription_cost,
                    token_count=None,
                    details={
                        "model": settings.TRANSCRIPTION_MODEL,
                        "duration_seconds": getattr(processor_media, "transcription_duration", 0.0)
                    }
                )
                db.add(trans_cost_rec)

            # Add LLM Vision analysis cost to KnowledgeCost
            llm_cost_rec = KnowledgeCost(
                knowledge_id=knowledge.id,
                cost_type="llm_analysis",
                amount=llm_cost,
                token_count=prompt_tokens + completion_tokens,
                details={
                    "model": settings.LLM_MODEL,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens
                }
            )
            db.add(llm_cost_rec)

            # Mark complete
            knowledge.status = KnowledgeStatus.COMPLETED
            knowledge.progress = 100
            knowledge.error_message = None
            db.commit()
            logger.info(
                f"[Celery] Multimodal Video processing successful. Chunks: {len(child_rows)}, Cost: {total_cost}"
            )

        except Exception as e:
            db.rollback()
            logger.exception(
                f"[Celery] Error processing Multimodal Video Knowledge {knowledge_id}: {e}"
            )
            if self.request.retries >= self.max_retries:
                knowledge.status = KnowledgeStatus.FAILED
                knowledge.error_message = str(e)
                db.commit()
                raise e
            else:
                raise self.retry(exc=e)

