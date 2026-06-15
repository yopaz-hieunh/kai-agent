import os
import asyncio
import httpx
import gradio as gr
from datetime import datetime

# Detect environment and configure backend URL
# Docker container connects internally to http://app:8000
# Local host connects to http://127.0.0.1:8001
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8001")

# Custom CSS for Premium Design & Aesthetics (Glassmorphism, Dark gradients, Micro-animations)
css = """
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=Plus+Jakarta+Sans:wght@300;400;500;600;700&display=swap');

:root, body, .gradio-container {
    font-family: 'Plus Jakarta Sans', 'Outfit', sans-serif !important;
    background-color: #0b0f19 !important;
    color: #f3f4f6 !important;
}

/* Header styling */
.header-container {
    background: linear-gradient(135deg, #1e1b4b 0%, #0f172a 100%);
    border: 1px solid #312e81;
    border-radius: 16px;
    padding: 30px;
    margin-bottom: 25px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
    text-align: center;
}

.header-title {
    font-size: 2.5rem;
    font-weight: 700;
    background: linear-gradient(90deg, #a78bfa 0%, #6366f1 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 10px;
    font-family: 'Outfit', sans-serif;
}

.header-subtitle {
    color: #9ca3af;
    font-size: 1.1rem;
}

/* Glassmorphism panel styling */
.glass-panel {
    background: rgba(17, 24, 39, 0.7) !important;
    backdrop-filter: blur(12px) !important;
    -webkit-backdrop-filter: blur(12px) !important;
    border: 1px solid rgba(255, 255, 255, 0.08) !important;
    border-radius: 16px !important;
    padding: 20px !important;
    box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.37) !important;
}

/* Styled buttons */
.gradient-btn {
    background: linear-gradient(90deg, #6366f1 0%, #4f46e5 100%) !important;
    color: white !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
    transition: all 0.3s ease !important;
    box-shadow: 0 4px 15px rgba(99, 102, 241, 0.4) !important;
}

.gradient-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 20px rgba(99, 102, 241, 0.6) !important;
    background: linear-gradient(90deg, #818cf8 0%, #6366f1 100%) !important;
}

/* Custom Status Badges */
.badge {
    padding: 4px 10px;
    border-radius: 12px;
    font-size: 0.8rem;
    font-weight: 600;
    display: inline-block;
}

.badge-pending {
    background-color: rgba(245, 158, 11, 0.15);
    color: #f59e0b;
    border: 1px solid rgba(245, 158, 11, 0.3);
}

.badge-processing {
    background-color: rgba(59, 130, 246, 0.15);
    color: #3b82f6;
    border: 1px solid rgba(59, 130, 246, 0.3);
    animation: pulse 1.8s infinite ease-in-out;
}

.badge-completed {
    background-color: rgba(16, 185, 129, 0.15);
    color: #10b981;
    border: 1px solid rgba(16, 185, 129, 0.3);
}

.badge-failed {
    background-color: rgba(239, 68, 68, 0.15);
    color: #ef4444;
    border: 1px solid rgba(239, 68, 68, 0.3);
}

@keyframes pulse {
    0%, 100% { opacity: 0.6; }
    50% { opacity: 1; }
}

/* Custom tables / grids */
.file-card {
    background: rgba(30, 41, 59, 0.4);
    border: 1px solid rgba(255, 255, 255, 0.05);
    border-radius: 12px;
    padding: 15px;
    margin-bottom: 12px;
    transition: all 0.2s ease;
}

.file-card:hover {
    border-color: rgba(99, 102, 241, 0.3);
    background: rgba(30, 41, 59, 0.6);
}

.file-icon {
    font-size: 1.5rem;
    margin-right: 10px;
}

/* Progress bar container */
.progress-bar-container {
    width: 100%;
    background-color: rgba(255, 255, 255, 0.08);
    border-radius: 6px;
    height: 8px;
    overflow: hidden;
    margin-top: 8px;
}

.progress-bar-fill {
    height: 100%;
    background: linear-gradient(90deg, #6366f1 0%, #10b981 100%);
    transition: width 0.4s ease;
}

/* Chunk viewer styling */
.chunk-box {
    background-color: #0d1321 !important;
    border: 1px solid #1e293b !important;
    border-radius: 10px !important;
    padding: 15px !important;
    margin-bottom: 15px !important;
}

.child-chunk-box {
    background-color: #111827 !important;
    border-left: 4px solid #6366f1 !important;
    border-radius: 4px !important;
    padding: 10px 15px !important;
    margin: 8px 0 !important;
}

.cost-tag {
    background: rgba(99, 102, 241, 0.1);
    color: #818cf8;
    border: 1px solid rgba(99, 102, 241, 0.2);
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 0.8rem;
    font-family: monospace;
}
"""

def get_file_icon(filename: str) -> str:
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".pdf":
        return "📄"
    elif ext in [".csv", ".xlsx"]:
        return "📊"
    elif ext in [".mp3", ".mp4"]:
        return "🎵"
    elif ext == ".docx":
        return "📝"
    else:
        return "📁"

# Helper function to query the health status of backend API
async def check_api_health():
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BACKEND_URL}/health", timeout=2.0)
            if resp.status_code == 200:
                return f"🟢 Connected to Backend: {BACKEND_URL}"
    except Exception:
        pass
    return f"🔴 Cannot connect to backend: {BACKEND_URL}. Please ensure the service is running."

# Async API calls
# Async API calls
async def upload_single_file(file_path: str, process_mode: str = "default") -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        file_name = os.path.basename(file_path)
        with open(file_path, "rb") as f:
            files = {"file": (file_name, f, "application/octet-stream")}
            data = {"process_mode": process_mode}
            resp = await client.post(f"{BACKEND_URL}/api/v1/knowledge/file/upload", files=files, data=data)
            if resp.status_code != 201:
                raise Exception(f"Failed to upload {file_name}: {resp.text}")
            return resp.json()

async def create_url_api(url: str, update_frequency: int | None) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as client:
        payload = {"url": url, "update_frequency": update_frequency}
        resp = await client.post(f"{BACKEND_URL}/api/v1/knowledge/url", json=payload)
        if resp.status_code != 201:
            raise Exception(f"Failed to create URL knowledge: {resp.text}")
        return resp.json()

async def create_faq_api(question: str, answer: str) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as client:
        payload = {"question": question, "answer": answer}
        resp = await client.post(f"{BACKEND_URL}/api/v1/knowledge/faq", json=payload)
        if resp.status_code != 201:
            raise Exception(f"Failed to create FAQ knowledge: {resp.text}")
        return resp.json()

async def create_article_api(title: str, content: str) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as client:
        payload = {"title": title, "content": content}
        resp = await client.post(f"{BACKEND_URL}/api/v1/knowledge/article", json=payload)
        if resp.status_code != 201:
            raise Exception(f"Failed to create Article knowledge: {resp.text}")
        return resp.json()

async def get_all_knowledges() -> list:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{BACKEND_URL}/api/v1/knowledge?limit=100")
            if resp.status_code == 200:
                return resp.json().get("items", [])
    except Exception as e:
        print(f"Error fetching knowledges: {e}")
    return []

async def get_knowledge_status(knowledge_id: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{BACKEND_URL}/api/v1/knowledge/{knowledge_id}/status")
            if resp.status_code == 200:
                return resp.json()
    except Exception as e:
        print(f"Error fetching status for {knowledge_id}: {e}")
    return {}

async def get_knowledge_details(knowledge_id: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{BACKEND_URL}/api/v1/knowledge/{knowledge_id}")
            if resp.status_code == 200:
                return resp.json()
    except Exception as e:
        print(f"Error fetching details for {knowledge_id}: {e}")
    return {}

async def get_knowledge_chunks(knowledge_id: str) -> list:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{BACKEND_URL}/api/v1/knowledge/{knowledge_id}/chunks")
            if resp.status_code == 200:
                return resp.json()
    except Exception as e:
        print(f"Error fetching chunks for {knowledge_id}: {e}")
    return []

async def delete_knowledge_api(knowledge_id: str):
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.delete(f"{BACKEND_URL}/api/v1/knowledge/{knowledge_id}")
            return resp.status_code == 204
    except Exception as e:
        print(f"Error deleting knowledge {knowledge_id}: {e}")
    return False


def toggle_input_groups(k_type):
    return (
        gr.update(visible=(k_type == "Tệp tin (File)")),
        gr.update(visible=(k_type == "Địa chỉ Web (URL)")),
        gr.update(visible=(k_type == "Câu hỏi thường gặp (FAQ)")),
        gr.update(visible=(k_type == "Bài viết (Article)"))
    )


# Ingestion orchestration and generator for real-time progress yielding
async def process_and_monitor_knowledge(k_type, files, url_val, url_freq, faq_q, faq_a, art_title, art_content, video_mode):
    yield gr.update(value="<div style='text-align:center; padding:20px;'>🔄 Đang gửi dữ liệu tri thức lên hệ thống...</div>"), gr.update()
    
    created_knowledges = []
    try:
        if k_type == "Tệp tin (File)":
            if not files:
                yield gr.update(value="<div style='text-align:center; padding:20px; color:#ef4444;'>❌ Vui lòng chọn ít nhất 1 file để upload.</div>"), gr.update()
                return
            tasks = []
            for f in files:
                ext = os.path.splitext(f.name.lower())[1]
                mode = "multimodal" if ext == ".mp4" and video_mode == "Multimodal (Phân tích hình ảnh + Lời thoại)" else "default"
                tasks.append(upload_single_file(f.name, process_mode=mode))
            created_knowledges = await asyncio.gather(*tasks)
            
        elif k_type == "Địa chỉ Web (URL)":
            if not url_val or not url_val.strip():
                yield gr.update(value="<div style='text-align:center; padding:20px; color:#ef4444;'>❌ Vui lòng nhập địa chỉ URL.</div>"), gr.update()
                return
            freq = int(url_freq) if url_freq is not None and str(url_freq).strip().isdigit() else None
            res = await create_url_api(url_val.strip(), freq)
            created_knowledges = [res]
            
        elif k_type == "Câu hỏi thường gặp (FAQ)":
            if not faq_q or not faq_q.strip() or not faq_a or not faq_a.strip():
                yield gr.update(value="<div style='text-align:center; padding:20px; color:#ef4444;'>❌ Vui lòng nhập đầy đủ Câu hỏi và Câu trả lời.</div>"), gr.update()
                return
            res = await create_faq_api(faq_q.strip(), faq_a.strip())
            created_knowledges = [res]
            
        elif k_type == "Bài viết (Article)":
            if not art_title or not art_title.strip() or not art_content or not art_content.strip():
                yield gr.update(value="<div style='text-align:center; padding:20px; color:#ef4444;'>❌ Vui lòng nhập đầy đủ Tiêu đề và Nội dung bài viết.</div>"), gr.update()
                return
            res = await create_article_api(art_title.strip(), art_content.strip())
            created_knowledges = [res]
            
        else:
            yield gr.update(value="<div style='text-align:center; padding:20px; color:#ef4444;'>❌ Loại tri thức không hợp lệ.</div>"), gr.update()
            return
            
    except Exception as e:
        yield gr.update(value=f"<div style='color:#ef4444; padding:20px; text-align:center;'>❌ Lỗi xử lý: {str(e)}</div>"), gr.update()
        return

    # Track status by knowledge ID
    active_jobs = {k["id"]: {"name": k["name"], "status": k["status"], "progress": k["progress"] or 0, "error": None} for k in created_knowledges}

    # Loop and poll statuses
    is_finished = False
    loop_count = 0
    while not is_finished and loop_count < 120: # Timeout after 4 minutes
        is_finished = True
        status_tasks = []
        for kid in active_jobs.keys():
            # If already done, don't poll
            if active_jobs[kid]["status"] in ["COMPLETED", "FAILED"]:
                continue
            is_finished = False
            status_tasks.append((kid, get_knowledge_status(kid)))

        if status_tasks:
            ids = [t[0] for t in status_tasks]
            coros = [t[1] for t in status_tasks]
            results = await asyncio.gather(*coros)
            for kid, res in zip(ids, results):
                if res:
                    active_jobs[kid]["status"] = res.get("status", "PENDING")
                    active_jobs[kid]["progress"] = res.get("progress") or 0
                    active_jobs[kid]["error"] = res.get("error_message")

        # Build Status Table HTML
        html_content = "<div>"
        for kid, job in active_jobs.items():
            icon = get_file_icon(job["name"]) if k_type == "Tệp tin (File)" else ("🌐" if k_type == "Địa chỉ Web (URL)" else ("❓" if k_type == "Câu hỏi thường gặp (FAQ)" else "📝"))
            status = job["status"]
            progress = job["progress"]
            error = job["error"]
            
            badge_class = f"badge badge-{status.lower()}"
            progress_bar = f'<div class="progress-bar-container"><div class="progress-bar-fill" style="width: {progress}%;"></div></div>'
            
            error_html = f'<div style="color:#ef4444; font-size:0.85rem; margin-top:5px;">⚠️ Lỗi: {error}</div>' if error else ''
            
            html_content += f"""
            <div class="file-card">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <div style="display:flex; align-items:center;">
                        <span class="file-icon">{icon}</span>
                        <div>
                            <strong style="font-size:1rem; color:#f3f4f6;">{job["name"]}</strong>
                            <div style="font-size:0.8rem; color:#9ca3af; margin-top:2px;">ID: {kid}</div>
                        </div>
                    </div>
                    <div>
                        <span class="{badge_class}">{status} ({progress}%)</span>
                    </div>
                </div>
                {progress_bar}
                {error_html}
            </div>
            """
        html_content += "</div>"
        
        yield gr.update(value=html_content), gr.update()
        
        if not is_finished:
            await asyncio.sleep(1.5)
            loop_count += 1

    # Final refresh of the documents list dropdown
    all_k = await get_all_knowledges()
    choices = [f"{k['name']} | Status: {k['status']} | ID: {k['id']}" for k in all_k]
    
    yield gr.update(), gr.update(choices=choices)



# Reload documents in DB dropdown
async def refresh_documents_dropdown():
    all_k = await get_all_knowledges()
    choices = [f"{k['name']} | Status: {k['status']} | ID: {k['id']}" for k in all_k]
    return gr.update(choices=choices)


# Delete selected document
async def delete_document(selected_doc_str):
    if not selected_doc_str:
        return "Vui lòng chọn tài liệu để xóa.", gr.update()
    
    # Extract ID
    try:
        doc_id = selected_doc_str.split(" | ID: ")[1].strip()
    except Exception:
        return "Tài liệu không hợp lệ.", gr.update()
        
    success = await delete_knowledge_api(doc_id)
    if success:
        all_k = await get_all_knowledges()
        choices = [f"{k['name']} | Status: {k['status']} | ID: {k['id']}" for k in all_k]
        return f"✅ Đã xóa thành công tài liệu: {selected_doc_str}", gr.update(choices=choices, value=None)
    else:
        return "❌ Gặp lỗi khi xóa tài liệu.", gr.update()


# Render chunk visualization and details for selected document
async def load_document_chunks_view(selected_doc_str):
    if not selected_doc_str:
        return gr.update(value=""), gr.update(value="Vui lòng chọn tài liệu để xem chi tiết.")
        
    try:
        doc_id = selected_doc_str.split(" | ID: ")[1].strip()
    except Exception:
        return gr.update(value=""), gr.update(value="Tên tài liệu không hợp lệ.")

    # 1. Fetch details & cost
    details = await get_knowledge_details(doc_id)
    if not details:
        return gr.update(value=""), gr.update(value="❌ Không thể tải thông tin chi tiết tài liệu.")

    # Extract metadata
    # Pydantic schemas standardizes returned dictionary fields
    parent_count = details.get("parent_chunk_count", 0)
    child_count = details.get("child_chunk_count", 0)
    source_detail = details.get("source_detail") or {}
    costs = details.get("costs") or []
    
    size_str = "N/A"
    if "size_bytes" in source_detail and source_detail["size_bytes"] is not None:
        size_bytes = float(source_detail["size_bytes"])
        if size_bytes > 1024 * 1024:
            size_str = f"{size_bytes / (1024 * 1024):.2f} MB"
        else:
            size_str = f"{size_bytes / 1024:.2f} KB"
            
    # Format Cost Details
    costs_html = '<div style="margin-top:10px; display:flex; gap:15px; flex-wrap:wrap;">'
    total_cost_amount = 0.0
    for cost in costs:
        c_type = cost.get("cost_type", "")
        amount = float(cost.get("amount", 0.0))
        total_cost_amount += amount
        tokens = cost.get("token_count")
        token_str = f" ({tokens} tokens)" if tokens else ""
        costs_html += f'<span class="cost-tag">💰 {c_type.capitalize()} Cost: ${amount:.8f}{token_str}</span>'
    
    costs_html += f'<span class="cost-tag" style="background:rgba(16,185,129,0.15); color:#10b981; border-color:rgba(16,185,129,0.3);">💵 Total Cost: ${total_cost_amount:.8f}</span>'
    costs_html += '</div>'

    # Build Header Details
    details_html = f"""
    <div style="background:rgba(30,41,59,0.5); padding:20px; border-radius:12px; border:1px solid rgba(255,255,255,0.05);">
        <h3 style="margin:0 0 10px 0; color:#f3f4f6;">📊 Thông Tin Tải Lên</h3>
        <table style="width:100%; border-collapse:collapse; color:#d1d5db; font-size:0.95rem;">
            <tr>
                <td style="padding:6px 0; width:150px; color:#9ca3af;">Tên tài liệu:</td>
                <td style="padding:6px 0; font-weight:600; color:#ffffff;">{details.get("name", "N/A")}</td>
            </tr>
            <tr>
                <td style="padding:6px 0; color:#9ca3af;">Nguồn:</td>
                <td style="padding:6px 0; text-transform:uppercase;">{details.get("source_type", "N/A")}</td>
            </tr>
            <tr>
                <td style="padding:6px 0; color:#9ca3af;">Dung lượng:</td>
                <td style="padding:6px 0;">{size_str}</td>
            </tr>
            <tr>
                <td style="padding:6px 0; color:#9ca3af;">Cấu trúc phân mảnh:</td>
                <td style="padding:6px 0;">
                    <span style="color:#818cf8; font-weight:600;">{parent_count} Parent Chunks</span>
                    &nbsp;|&nbsp;
                    <span style="color:#10b981; font-weight:600;">{child_count} Child Chunks</span>
                </td>
            </tr>
        </table>
        {costs_html}
    </div>
    """

    # 2. Fetch chunks
    chunks = await get_knowledge_chunks(doc_id)
    if not chunks:
        chunks_markdown = """
        <div style="text-align:center; padding:40px; color:#9ca3af; background:rgba(30,41,59,0.2); border-radius:12px;">
            ⚠️ Tài liệu chưa tạo ra các chunk văn bản nào hoặc đang chờ xử lý.
        </div>
        """
        return gr.update(value=details_html), gr.update(value=chunks_markdown)

    # Render Chunks visualization in HTML
    chunks_html = ""
    for idx, p in enumerate(chunks):
        p_index = p.get("chunk_index", 0)
        p_content = p.get("content", "")
        p_meta = p.get("metadata", {})
        children = p.get("child_chunks", [])
        
        # Format metadata dictionary
        meta_badges = ""
        for k, v in p_meta.items():
            meta_badges += f'<span style="background:rgba(255,255,255,0.06); padding:2px 6px; border-radius:4px; font-size:0.75rem; margin-right:5px; color:#cbd5e1;">{k}: {v}</span>'

        children_html = ""
        for c in children:
            c_idx = c.get("chunk_index", 0)
            c_content = c.get("content", "")
            c_tokens = c.get("token_count", 0)
            c_cost = c.get("embedding_cost", 0.0)
            
            children_html += f"""
            <div class="child-chunk-box">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:5px;">
                    <span style="color:#818cf8; font-size:0.8rem; font-weight:600;">⚡ Child Chunk #{c_idx}</span>
                    <span style="font-size:0.75rem; color:#9ca3af;">{c_tokens} tokens | Cost: ${c_cost:.8f}</span>
                </div>
                <div style="color:#d1d5db; font-size:0.9rem; white-space:pre-wrap; font-family:sans-serif; line-height:1.4;">{c_content}</div>
            </div>
            """

        chunks_html += f"""
        <div class="chunk-box" style="margin-bottom:20px; border:1px solid rgba(99, 102, 241, 0.15);">
            <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #1e293b; padding-bottom:10px; margin-bottom:10px;">
                <span style="font-size:1.05rem; font-weight:600; color:#a78bfa;">📦 Parent Chunk #{p_index}</span>
                <div>
                    {meta_badges}
                </div>
            </div>
            <div style="background:rgba(255,255,255,0.02); padding:12px; border-radius:6px; border:1px solid rgba(255,255,255,0.03); color:#f3f4f6; font-size:0.95rem; white-space:pre-wrap; font-family:sans-serif; line-height:1.5; margin-bottom:12px;">{p_content}</div>
            
            <details style="margin-top:10px;">
                <summary style="cursor:pointer; color:#6366f1; font-weight:600; font-size:0.9rem; user-select:none;">
                    📂 Xem {len(children)} Child Chunks (Small-to-Big)
                </summary>
                <div style="margin-top:10px; padding-left:10px; border-left:1px dashed #374151;">
                    {children_html}
                </div>
            </details>
        </div>
        """

    return gr.update(value=details_html), gr.update(value=chunks_html)


# Assemble UI blocks
with gr.Blocks(title="RAG Document Ingestion & Chunk Analyzer") as demo:
    
    # Header Section
    with gr.Group(elem_classes=["header-container"]):
        gr.HTML(f"""

        <h1 class="header-title">🚀 RAG Document Ingestion Dashboard</h1>
        <p class="header-subtitle">Upload documents in parallel, monitor tokenization workflow, and inspect hierarchically structured small-to-big text chunks.</p>
        """)
        api_status = gr.Markdown(value="Checking API health...", elem_id="api-status-text")
        
    with gr.Row():
        # Left Panel - Upload & Monitoring
        with gr.Column(scale=5, elem_classes=["glass-panel"]):
            gr.Markdown("### 📂 Thêm Tri Thức Vào Hệ Thống")
            
            k_type = gr.Dropdown(
                choices=["Tệp tin (File)", "Địa chỉ Web (URL)", "Câu hỏi thường gặp (FAQ)", "Bài viết (Article)"],
                value="Tệp tin (File)",
                label="Loại tri thức đầu vào",
                interactive=True
            )
            
            # Group 1: File Ingestion
            with gr.Group(visible=True) as file_group:
                file_input = gr.File(
                    label="Chọn tài liệu (Hỗ trợ kéo thả nhiều file cùng lúc)",
                    file_count="multiple",
                    file_types=[".pdf", ".txt", ".docx", ".csv", ".xlsx", ".mp3", ".mp4"],
                    elem_id="document-uploader"
                )
                video_mode = gr.Radio(
                    choices=["Default (Chỉ dịch lời thoại)", "Multimodal (Phân tích hình ảnh + Lời thoại)"],
                    value="Default (Chỉ dịch lời thoại)",
                    label="Chế độ xử lý Video (chỉ áp dụng cho file MP4)"
                )
            
            # Group 2: URL Ingestion
            with gr.Group(visible=False) as url_group:
                url_input = gr.Textbox(
                    label="Địa chỉ URL (hỗ trợ cào dữ liệu qua Firecrawl)",
                    placeholder="https://example.com/page",
                    elem_id="url-input"
                )
                url_freq = gr.Number(
                    label="Tần suất tự động cập nhật (phút)",
                    value=None,
                    precision=0,
                    elem_id="url-frequency"
                )
                
            # Group 3: FAQ Ingestion
            with gr.Group(visible=False) as faq_group:
                faq_q = gr.Textbox(
                    label="Câu hỏi",
                    placeholder="Nhập câu hỏi...",
                    elem_id="faq-question"
                )
                faq_a = gr.TextArea(
                    label="Câu trả lời",
                    placeholder="Nhập câu trả lời...",
                    elem_id="faq-answer",
                    lines=4
                )
                
            # Group 4: Article Ingestion
            with gr.Group(visible=False) as article_group:
                art_title = gr.Textbox(
                    label="Tiêu đề bài viết",
                    placeholder="Nhập tiêu đề...",
                    elem_id="art-title"
                )
                art_content = gr.TextArea(
                    label="Nội dung bài viết",
                    placeholder="Nhập nội dung văn bản...",
                    elem_id="art-content",
                    lines=8
                )
            
            upload_btn = gr.Button("🚀 Thêm tri thức & Bắt đầu xử lý", variant="primary", elem_classes=["gradient-btn"])
            
            gr.Markdown("---")
            gr.Markdown("### ⏳ Tiến Trình Xử Lý Tài Liệu")
            status_output = gr.HTML(
                value="<div style='text-align:center; padding:20px; color:#9ca3af;'>Chưa có tài liệu nào được đưa vào hàng đợi xử lý.</div>",
                elem_id="live-progress-container"
            )

        # Right Panel - Chunk Details Inspector
        with gr.Column(scale=7, elem_classes=["glass-panel"]):
            gr.Markdown("### 🔍 Trình Duyệt Chunk (Parent-Child)")
            
            with gr.Row():
                doc_select = gr.Dropdown(
                    label="Chọn tài liệu đã lưu trong hệ thống",
                    choices=[],
                    value=None,
                    interactive=True,
                    elem_id="document-selector"
                )
                refresh_btn = gr.Button("🔄 Tải lại danh sách", size="sm")
                delete_btn = gr.Button("🗑️ Xóa tài liệu", size="sm", variant="stop")

            action_status = gr.Markdown(value="", visible=True)
            
            gr.Markdown("#### 📈 Chi tiết tài liệu")
            doc_info_panel = gr.HTML(
                value="<div style='color:#9ca3af;'>Vui lòng chọn tài liệu từ danh sách phía trên để xem siêu dữ liệu và chi phí.</div>",
                elem_id="doc-metadata-panel"
            )
            
            gr.Markdown("#### 📦 Parent-Child Chunks")
            chunks_panel = gr.HTML(
                value="<div style='color:#9ca3af;'>Nội dung các chunk sau khi phân mảnh sẽ được hiển thị ở đây.</div>",
                elem_id="chunks-visualization-panel"
            )

    # Event Bindings
    demo.load(check_api_health, outputs=[api_status])
    demo.load(refresh_documents_dropdown, outputs=[doc_select])
    
    # Toggle inputs visibility on selection change
    k_type.change(
        fn=toggle_input_groups,
        inputs=[k_type],
        outputs=[file_group, url_group, faq_group, article_group]
    )
    
    refresh_btn.click(
        fn=refresh_documents_dropdown,
        inputs=None,
        outputs=[doc_select]
    )
    
    upload_btn.click(
        fn=process_and_monitor_knowledge,
        inputs=[k_type, file_input, url_input, url_freq, faq_q, faq_a, art_title, art_content, video_mode],
        outputs=[status_output, doc_select]
    )
    
    doc_select.change(
        fn=load_document_chunks_view,
        inputs=[doc_select],
        outputs=[doc_info_panel, chunks_panel]
    )
    
    delete_btn.click(
        fn=delete_document,
        inputs=[doc_select],
        outputs=[action_status, doc_select]
    )


if __name__ == "__main__":
    # Launch app on port 7861
    demo.launch(server_name="0.0.0.0", server_port=7861, share=True, css=css)
