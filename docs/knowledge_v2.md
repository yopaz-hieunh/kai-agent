# Hướng Dẫn & Tài Liệu Triển Khai Hệ Thống Tri Thức (Knowledge Base v2)

Hệ thống Quản lý Tri Thức (Knowledge Management) v2 được nâng cấp từ kiến trúc đơn bản của v1 sang kiến trúc đa hình (Polymorphic Association) cùng với việc tối ưu hóa quy trình xử lý background bằng **Celery & Redis**.

---

## 1. Những Thay Đổi So Với Phiên Bản Cũ (v1)

| Tính năng / Đặc tả | Phiên bản v1 | Phiên bản v2 (Hiện tại) |
|---|---|---|
| **Cơ sở dữ liệu** | 1 bảng `documents` chứa chung mọi loại metadata | Thiết kế đa hình: Bảng `knowledges` liên kết đến các bảng nguồn chuyên biệt: `files`, `web_urls`, `faqs`, `articles`. |
| **Bảng Folder** | Chưa có bảng hoặc chỉ hỗ trợ trên model | Bổ sung bảng `folders` để phân vùng logic (tạm thời để null trong code). |
| **Xử lý background** | `asyncio.create_task()` (chạy in-process, mất task khi restart, không retry) | **Celery + Redis** (fault-tolerant, hỗ trợ retry, soft/hard time limits). |
| **Nguồn dữ liệu mới** | Chỉ xử lý File | Hỗ trợ thêm: **Web URL** (Firecrawl Scraper), **FAQ** (Q&A Pairs), **Article** (Plain Text). |
| **Theo dõi chi phí** | Chứa trực tiếp chi phí embedding trong bảng chunks | Bảng `knowledge_costs` theo dõi chi tiết chi phí xử lý (embedding, crawl, ocr) kết hợp với `Knowledge`. |
| **Soft Delete** | Chưa được triển khai hoặc chỉ hỗ trợ `documents` | Bổ sung `is_deleted` ở bảng `knowledges` và toàn bộ các bảng nguồn (`files`, `web_urls`, `faqs`, `articles`). |

---

## 2. Thiết Kế Database Schema v2

```
                                 [ folders ]
                                      │ (1:N, SET NULL)
                                      ▼
                               [ knowledges ] ◄─────── [ knowledge_costs ]
                                 (is_deleted)              (embedding/crawl)
                                  id / name
                                      │
                   ┌──────────┬───────┴──────┬───────────┐
                   ▼          ▼              ▼           ▼
               [ files ] [ web_urls ]    [ faqs ]   [ articles ]
             (is_deleted)(is_deleted)  (is_deleted) (is_deleted)
                                      
                                      │ (1:N)
                                      ▼
                               [ parent_chunks ]
                                      │ (1:N)
                                      ▼
                               [ child_chunks ] (Vector 1536D)
```

---

## 3. Các Chức Năng Chính & Xử Lý Tri Thức

### 3.1. Xử lý File (`SourceType.FILE`)
- Quy trình: Upload file → Lưu disk → Tạo `File` & `Knowledge` record → Đẩy task Celery.
- Celery task `process_file_knowledge` sẽ tải file, tự động chọn parser tương ứng (`pdf`, `docx`, `txt`, `csv`, `xlsx`), chunk và embed các child chunks qua OpenAI API.

### 3.2. Xử lý URL (`SourceType.URL`)
- Quy trình: Gửi URL → Tạo `WebUrl` & `Knowledge` record → Đẩy task Celery.
- Celery task `process_url_knowledge` sử dụng **Firecrawl** để scrape 1 trang duy nhất, chuyển đổi sang Markdown sạch, sau đó tiến hành chunk và embed.

### 3.3. Xử lý FAQ (`SourceType.FAQ`)
- Quy trình: Gửi Question + Answer → Tạo `Faq` & `Knowledge` record → Đẩy task Celery.
- FAQ được gộp thành: `Question: <faq.question>\n\nAnswer: <faq.answer>` sau đó được xử lý như plain text thông thường (chunk & embed).

### 3.4. Xử lý Article (`SourceType.ARTICLE`)
- Quy trình: Gửi Title + Content → Tạo `Article` & `Knowledge` record → Đẩy task Celery.
- Article được xử lý bằng `TXTProcessor` để chia nhỏ thành parent và child chunks, sau đó lấy embedding.

---

## 4. Hướng Dẫn Sử Dụng API

API Router prefix: `/api/v1/knowledge`

### 4.1. Thêm mới Tri thức

#### Thêm mới FAQ (Q&A)
- **Method & Path**: `POST /api/v1/knowledge/faq`
- **Request Body**:
```json
{
  "question": "Quy trình làm việc trên cao như thế nào?",
  "answer": "Nhân viên phải thắt dây an toàn, kiểm tra giàn giáo trước khi leo...",
  "company_id": null
}
```

#### Thêm mới URL (Scrape qua Firecrawl)
- **Method & Path**: `POST /api/v1/knowledge/url`
- **Request Body**:
```json
{
  "url": "https://chinhphu.vn/van-ban-luat-xay-dung",
  "update_frequency": 60,
  "company_id": null
}
```

#### Thêm mới Article (Nhập text trực tiếp)
- **Method & Path**: `POST /api/v1/knowledge/article`
- **Request Body**:
```json
{
  "title": "Tiêu chuẩn giàn giáo năm 2026",
  "content": "Giàn giáo phải làm bằng thép ống phi 48, độ dày tối thiểu 2mm...",
  "company_id": null
}
```

#### Thêm mới File (Upload Multipart)
- **Method & Path**: `POST /api/v1/knowledge/file/upload`
- **Request (Form Data)**:
  - `file`: (File binary)
  - `company_id`: (UUID string, optional)

---

### 4.2. Quản lý Tri thức

#### Xem danh sách Tri thức (Có filter & phân trang)
- **Method & Path**: `GET /api/v1/knowledge?limit=20&offset=0&source_type=faq&status=COMPLETED`

#### Xem chi tiết Tri thức (Gồm chunks & chi phí)
- **Method & Path**: `GET /api/v1/knowledge/{id}`
- **Response**: Trả về thông tin chi tiết của Knowledge, số lượng chunks, danh sách chi phí xử lý và nội dung chi tiết gốc trong `source_detail`.

#### Cập nhật FAQ / Article / URL (Trigger reprocessing tự động)
- **Method & Path**: `PUT /api/v1/knowledge/faq/{faq_id}`
- **Request Body**:
```json
{
  "question": "Câu hỏi mới",
  "answer": "Câu trả lời mới"
}
```
*(Hệ thống sẽ cập nhật FAQ, reset status tri thức về PENDING, xóa các chunks cũ và xếp hàng chạy lại task Celery).*

#### Xóa Tri thức (Soft Delete)
- **Method & Path**: `DELETE /api/v1/knowledge/{id}`
- *(Hệ thống sẽ set `is_deleted = true` ở `knowledges` và bảng source tương ứng như `faqs`, đồng thời hard-delete parent/child chunks để giải phóng tài nguyên vector database).*

---

## 5. Hướng Dẫn Vận Hành Hệ Thống

### 5.1. Khởi chạy Services qua Docker Compose
Khởi chạy Postgres + Redis + Celery worker trong background:
```bash
docker compose up -d postgres redis celery_worker
```

Celery worker sẽ được chạy với cấu hình sau để tối ưu hóa trên macOS:
- **Pool**: `threads` (Bypass vấn đề fork() trên macOS, rất phù hợp cho tasks I/O-bound).
- **Concurrency**: 4 threads.

### 5.2. Chạy database migrations
Chạy lệnh upgrade Alembic để khởi tạo các bảng mới:
```bash
uv run alembic upgrade head
```

### 5.3. Chạy Unit Tests
Bộ test suite đã được viết đầy đủ và mock các dịch vụ ngoài (LLM/OpenAI/Firecrawl) để chạy độc lập cực nhanh:
```bash
# Chạy toàn bộ tests tri thức
PYTHONPATH=. uv run pytest tests/test_knowledge/

# Chạy test kèm báo cáo coverage
PYTHONPATH=. uv run pytest tests/test_knowledge/ --cov=rag_pipeline
```
