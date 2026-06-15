# Hướng dẫn triển khai tri thức từ MP3 và MP4

## 1. Mục tiêu

Bổ sung khả năng đưa file `.mp3` và `.mp4` vào Knowledge Base hiện tại:

1. Upload và lưu file như các tài liệu thông thường.
2. Dùng OpenAI Audio Transcriptions API để chuyển lời nói thành text.
3. Đưa transcript qua luồng chunk, embedding và tìm kiếm hiện có.

Giới hạn:

- Chỉ dùng model OpenAI để phân tích media.
- Dung lượng tối đa: 25 MB mỗi file.
- MP4 chỉ xử lý phần âm thanh/lời nói. Nội dung chỉ xuất hiện trong hình ảnh hoặc slide sẽ không được trích xuất.

## 2. Thiết kế đề xuất

Giữ nguyên kiến trúc hiện tại:

```text
Upload MP3/MP4
    -> File + Knowledge
    -> Celery process_file_knowledge
    -> MediaProcessor
    -> OpenAI transcription
    -> transcript text
    -> parent chunks
    -> child chunks
    -> OpenAI embeddings
    -> pgvector
    -> buildmore_agent RAG
```

Không cần:

- Thêm `SourceType.AUDIO` hoặc `SourceType.VIDEO`.
- Thêm bảng transcript.
- Thêm Celery task riêng.
- Cài đặt `ffmpeg`.
- Thay đổi `SearchService` hoặc `buildmore_agent`.

OpenAI nhận trực tiếp cả MP3 và MP4. File upload của Audio API hiện có giới hạn 25 MB.

## 3. Thêm cấu hình transcription

Sửa `shared/config.py`:

```python
# OpenAI
OPENAI_API_KEY: str = ""
TRANSCRIPTION_MODEL: str = "gpt-4o-mini-transcribe"
```

Model mặc định đề xuất:

```env
TRANSCRIPTION_MODEL=gpt-4o-mini-transcribe
```

Nếu transcript chứa nhiều thuật ngữ chuyên ngành khó nhận dạng, có thể đổi thành:

```env
TRANSCRIPTION_MODEL=gpt-4o-transcribe
```

## 4. Tạo MediaProcessor

Tạo file `rag_pipeline/processors/media_processor.py`:

```python
from openai import AsyncOpenAI

from rag_pipeline.processors.txt_processor import TXTProcessor
from shared.config import settings


class MediaProcessor(TXTProcessor):
    def __init__(self):
        super().__init__()
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY or None)

    async def extract_text(self, file_path: str) -> str:
        with open(file_path, "rb") as media_file:
            result = await self.client.audio.transcriptions.create(
                model=settings.TRANSCRIPTION_MODEL,
                file=media_file,
            )

        transcript = result.text.strip()
        if not transcript:
            raise ValueError("Không tìm thấy lời nói trong file media")

        return transcript

    async def create_parent_chunks(self, content: str, file_name: str):
        chunks = await super().create_parent_chunks(content, file_name)
        for chunk in chunks:
            chunk.metadata["type"] = "media"
        return chunks
```

`MediaProcessor` kế thừa `TXTProcessor` để tái sử dụng logic tạo parent chunks. Logic tạo child chunks tiếp tục được kế thừa từ `BaseProcessor`.

## 5. Export processor

Sửa `rag_pipeline/processors/__init__.py`:

```python
from rag_pipeline.processors.media_processor import MediaProcessor
```

Thêm vào `__all__`:

```python
"MediaProcessor",
```

## 6. Chọn processor theo extension

Sửa import trong `rag_pipeline/tasks.py`:

```python
from rag_pipeline.processors import (
    TXTProcessor,
    DOCXProcessor,
    PDFProcessor,
    TabularProcessor,
    URLProcessor,
    MediaProcessor,
)
```

Cập nhật `detect_file_processor`:

```python
def detect_file_processor(filename: str):
    ext = os.path.splitext(filename.lower())[1]

    if ext == ".txt":
        return TXTProcessor()
    if ext == ".docx":
        return DOCXProcessor()
    if ext == ".pdf":
        return PDFProcessor()
    if ext in {".csv", ".xlsx"}:
        return TabularProcessor()
    if ext in {".mp3", ".mp4"}:
        return MediaProcessor()

    raise ValueError(f"Định dạng file không được hỗ trợ: {ext}")
```

Không nên giữ fallback về `TXTProcessor`, vì file binary không được hỗ trợ có thể bị đọc sai thành plain text.

## 7. Kiểm tra file upload

Sửa `rag_pipeline/services/knowledge_service.py`.

Thêm các hằng số ở đầu file:

```python
MEDIA_EXTENSIONS = {".mp3", ".mp4"}
MAX_MEDIA_SIZE_BYTES = 25 * 1024 * 1024
```

Sau khi đọc file:

```python
file_bytes = await file.read()
file_name = file.filename or ""
extension = os.path.splitext(file_name.lower())[1]

if extension in MEDIA_EXTENSIONS and len(file_bytes) > MAX_MEDIA_SIZE_BYTES:
    raise ValueError("File MP3/MP4 không được vượt quá 25 MB")
```

Khi tạo `File`, xác định `file_kind`:

```python
file_kind = {
    ".mp3": "audio",
    ".mp4": "video",
}.get(extension, "document")

db_file = File(
    storage_key=file_path,
    original_filename=file_name,
    content_type=file.content_type or "application/octet-stream",
    size_bytes=len(file_bytes),
    file_kind=file_kind,
    company_id=company_id,
    created_by=created_by,
)
```

Không cần migration vì `files.file_kind` hiện là `String`.

Nên kiểm tra extension thay vì chỉ tin vào `content_type`, vì MIME type do client gửi lên và có thể không chính xác.

## 8. Theo dõi chi phí

Phiên bản đầu chỉ cần giữ cách tính embedding cost hiện tại.

Chưa cần ghi transcription cost vì:

- Không ảnh hưởng đến luồng xử lý tri thức.
- Cách tính chi phí transcription khác embedding.
- Việc thêm cost tracking không nên chặn chức năng ingest media.

Có thể bổ sung sau bằng một record:

```python
KnowledgeCost(
    knowledge_id=knowledge.id,
    cost_type="transcription",
    amount=calculated_cost,
    details={"model": settings.TRANSCRIPTION_MODEL},
)
```

## 9. Test tối thiểu

### Test chọn processor

```python
def test_detect_media_processor():
    assert isinstance(detect_file_processor("meeting.mp3"), MediaProcessor)
    assert isinstance(detect_file_processor("training.mp4"), MediaProcessor)
```

### Test MediaProcessor

Mock OpenAI, không gọi API thật:

```python
from unittest.mock import AsyncMock, patch


async def test_media_processor_extract_text(tmp_path):
    media_path = tmp_path / "meeting.mp3"
    media_path.write_bytes(b"mock media")

    with patch(
        "rag_pipeline.processors.media_processor.AsyncOpenAI"
    ) as client_class:
        client = client_class.return_value
        client.audio.transcriptions.create = AsyncMock()
        client.audio.transcriptions.create.return_value.text = (
            "Nội dung cuộc họp an toàn lao động."
        )

        processor = MediaProcessor()
        result = await processor.extract_text(str(media_path))

    assert "an toàn lao động" in result
```

### Test giới hạn dung lượng

Mock `UploadFile.read()` trả về dữ liệu lớn hơn 25 MB và kiểm tra service trả lỗi:

```python
with pytest.raises(ValueError, match="25 MB"):
    await knowledge_service.upload_file(
        file=oversized_media,
        company_id=None,
        created_by=None,
        db=db,
    )
```

### Test task

Mock `MediaProcessor.extract_text` và `EmbeddingService.embed_texts`, sau đó kiểm tra:

- `Knowledge.status == COMPLETED`.
- Có `ParentChunk`.
- Có `ChildChunk`.
- Nội dung transcript xuất hiện trong chunk.

## 10. Kiểm thử thủ công

Upload:

```bash
curl -X POST \
  "http://localhost:8000/api/v1/knowledge/file/upload" \
  -F "file=@sample.mp3"
```

Kiểm tra trạng thái:

```bash
curl \
  "http://localhost:8000/api/v1/knowledge/<knowledge_id>/status"
```

Khi hoàn tất, thử tìm kiếm một câu có nội dung xuất hiện trong audio:

```bash
curl -X POST \
  "http://localhost:8000/api/v1/search" \
  -H "Content-Type: application/json" \
  -d '{"query":"quy định an toàn được nhắc đến trong cuộc họp","top_k":5}'
```

## 11. Lưu ý vận hành

- API phải từ chối media lớn hơn 25 MB trước khi ghi file và tạo database record.
- Celery task hiện có time limit 10 phút. Nên giữ nguyên ở phiên bản đầu và chỉ điều chỉnh khi có số liệu thực tế.
- Nếu OpenAI transcription lỗi, cơ chế retry hiện tại của `process_file_knowledge` sẽ tự chạy lại tối đa ba lần.
- Transcript có thể chứa dữ liệu nhạy cảm. Chính sách lưu file và xóa Knowledge hiện tại cũng sẽ xóa file media vật lý.
- Không truyền transcript sang một LLM khác để làm sạch ở phiên bản đầu. Việc chunk trực tiếp transcript là đủ cho RAG và giữ số lần gọi model ở mức thấp nhất.

## 12. Phạm vi nâng cấp sau này

Chỉ bổ sung khi có yêu cầu thực tế:

- Speaker diarization cho cuộc họp nhiều người.
- Timestamp cho từng đoạn transcript.
- Prompt chứa từ vựng chuyên ngành để tăng độ chính xác.
- Trích frame và dùng OpenAI vision để đọc slide/hình ảnh trong MP4.
- Theo dõi transcription cost.

Các tính năng trên không thuộc phiên bản triển khai tối giản.

## 13. Tài liệu OpenAI

- [Speech to text](https://developers.openai.com/api/docs/guides/speech-to-text)
- [Create transcription API](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create)

