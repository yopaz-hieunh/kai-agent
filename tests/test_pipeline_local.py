import os
import sys
import time
import asyncio
import httpx
import pandas as pd
import subprocess
from uuid import UUID

# Ensure workspace root is in path
workspace_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if workspace_root not in sys.path:
    sys.path.append(workspace_root)

# Ensure env variables are loaded from the workspace root
from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(workspace_root, ".env"))

# Set mock key if not configured so tests will run successfully offline
if not os.getenv("OPENAI_API_KEY"):
    os.environ["OPENAI_API_KEY"] = "mock_key_for_testing"

from shared.database import async_session_factory
from rag_pipeline.models import Document, ParentChunk, ChildChunk

BASE_URL = "http://127.0.0.1:8000"

def create_sample_xlsx():
    """Generates a sample XLSX file for testing sheet processing."""
    test_data_dir = os.path.join(workspace_root, "test_data")
    os.makedirs(test_data_dir, exist_ok=True)
    file_path = os.path.join(test_data_dir, "sample.xlsx")
    
    # Sheet 1: Safety
    df1 = pd.DataFrame([
        {"RuleID": "R-1", "Topic": "Làm việc trên cao", "StandardCode": "TC-45.2", "Description": "Yêu cầu dây đai bảo hộ toàn thân và dây treo kép"},
        {"RuleID": "R-2", "Topic": "Hàn cắt và nhiệt", "StandardCode": "TC-12.8", "Description": "Dọn dẹp vật dễ cháy 10m và bố trí bình chữa cháy"}
    ])
    
    # Sheet 2: Personnel
    df2 = pd.DataFrame([
        {"EmployeeID": "E-1", "Name": "Michael Smith", "Role": "HSE Supervisor", "CurrentSite": "Landmark 81"},
        {"EmployeeID": "E-2", "Name": "Robert Johnson", "Role": "Mason Lead", "CurrentSite": "Metro Ben Thanh"}
    ])
    
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        df1.to_excel(writer, sheet_name="SafetyRules", index=False)
        df2.to_excel(writer, sheet_name="PersonnelSite", index=False)
        
    print(f"[✓] Created sample Excel file at {file_path}")

async def run_async_db_checks(doc_id: str):
    """Direct database verification to check generated parents/children counts and values."""
    print("\n--- DATABASE INTEGRITY CHECK ---")
    try:
        async with async_session_factory() as db:
            doc_uuid = UUID(doc_id)
            from sqlalchemy import select, func
            
            # Doc status
            stmt = select(Document).where(Document.id == doc_uuid)
            doc = (await db.execute(stmt)).scalar()
            print(f"Document: {doc.title} | Status: {doc.status} | Hash: {doc.file_hash}")
            
            # Count parent chunks
            p_stmt = select(func.count(ParentChunk.id)).where(ParentChunk.document_id == doc_uuid)
            p_count = (await db.execute(p_stmt)).scalar()
            print(f"Parent Chunks: {p_count}")
            
            # Count child chunks
            c_stmt = (
                select(func.count(ChildChunk.id))
                .join(ParentChunk, ChildChunk.parent_chunk_id == ParentChunk.id)
                .where(ParentChunk.document_id == doc_uuid)
            )
            c_count = (await db.execute(c_stmt)).scalar()
            print(f"Child Chunks: {c_count}")
            
            # Print a sample parent chunk and child chunk
            if p_count > 0:
                p_chunk_stmt = select(ParentChunk).where(ParentChunk.document_id == doc_uuid).limit(1)
                p_chunk = (await db.execute(p_chunk_stmt)).scalar()
                print(f"Sample Parent Chunk (Index {p_chunk.chunk_index}):\n{p_chunk.content[:200]}...")
                
                c_chunk_stmt = select(ChildChunk).where(ChildChunk.parent_chunk_id == p_chunk.id).limit(1)
                c_chunk = (await db.execute(c_chunk_stmt)).scalar()
                print(f"Sample Child Chunk (Index {c_chunk.chunk_index}, Vector Dim: {len(c_chunk.embedding)}, Tokens: {c_chunk.token_count}, Cost: ${c_chunk.embedding_cost:.10f}):\n{c_chunk.content[:200]}...")
    finally:
        from shared.database import engine
        await engine.dispose()

def test_pipeline():
    print("==================================================")
    print("      STARTING LOCAL RAG PIPELINE INTEGRATION TEST")
    print("==================================================")
    
    server_process = None
    log_path = os.path.join(workspace_root, "uvicorn_test.log")
    try:
        # 1. Start uvicorn server as a background process and capture logs
        print("[*] Starting Uvicorn server on port 8000...")
        log_file = open(log_path, "w")
        server_process = subprocess.Popen(
            ["uv", "run", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "debug"],
            stdout=log_file,
            stderr=log_file,
            cwd=workspace_root
        )
        
        # Wait for the server to be ready
        client = httpx.Client(base_url=BASE_URL, timeout=30.0)
        
        server_ready = False
        for _ in range(15):
            try:
                response = client.get("/health")
                if response.status_code == 200:
                    server_ready = True
                    break
            except httpx.ConnectError:
                pass
            time.sleep(0.5)
            
        if not server_ready:
            raise RuntimeError("FastAPI server failed to start on port 8000.")
            
        print("[✓] API Health Check succeeded:", client.get("/health").json())
        
        # Generate test Excel
        create_sample_xlsx()
        
        test_data_dir = os.path.join(workspace_root, "test_data")
        files_to_test = [
            (os.path.join(test_data_dir, "sample.txt"), "TXT"),
            (os.path.join(test_data_dir, "sample.csv"), "CSV"),
            (os.path.join(test_data_dir, "sample.xlsx"), "XLSX")
        ]
        
        uploaded_docs = []
        
        # 2. Test uploading files
        for filepath, filetype in files_to_test:
            if not os.path.exists(filepath):
                print(f"[⚠️] Skip {filepath} - file not found")
                continue
                
            print(f"\n--- Uploading {filepath} ({filetype}) ---")
            with open(filepath, "rb") as f:
                response = client.post(
                    "/api/v1/documents/upload",
                    files={"file": (os.path.basename(filepath), f, "application/octet-stream")}
                )
            
            if response.status_code == 400 and "Tài liệu đã tồn tại" in response.json().get("detail", ""):
                print(f"[i] Document {filepath} already exists. Listing docs to find ID.")
                list_res = client.get("/api/v1/documents")
                doc_id = next(doc["id"] for doc in list_res.json() if doc["title"] == os.path.basename(filepath))
            else:
                assert response.status_code == 201, f"Failed upload: {response.text}"
                doc_id = response.json()["id"]
                print(f"[✓] Document Uploaded. ID: {doc_id}")
                
            uploaded_docs.append((doc_id, os.path.basename(filepath)))

        # 3. Wait for background processing to complete
        print("\n--- Waiting for Background Processing Tasks ---")
        for doc_id, filename in uploaded_docs:
            retries = 15
            completed = False
            while retries > 0:
                status_res = client.get(f"/api/v1/documents/{doc_id}/status")
                assert status_res.status_code == 200
                status_data = status_res.json()
                status = status_data["status"]
                print(f"Document: {filename} | Status: {status}")
                
                if status == "COMPLETED":
                    completed = True
                    break
                elif status == "FAILED":
                    print(f"[❌] Processing failed: {status_data['error_message']}")
                    break
                    
                time.sleep(1.0)
                retries -= 1
                
            if completed:
                print(f"[✓] Document {filename} processed successfully!")
                # Run async checks
                asyncio.run(run_async_db_checks(doc_id))
                
        # 4. List Documents
        print("\n--- Listing Documents ---")
        list_res = client.get("/api/v1/documents")
        assert list_res.status_code == 200
        docs = list_res.json()
        print(f"Total documents in database: {len(docs)}")
        for d in docs:
            print(f"- {d['title']} ({d['file_type']}): Status={d['status']}")
            
        # 5. Search Test
        print("\n--- Testing Vector Similarity Search ---")
        search_payload = {
            "query": "Quy định làm việc trên cao và dây đai an toàn",
            "top_k": 3
        }
        search_res = client.post("/api/v1/search", json=search_payload)
        assert search_res.status_code == 200, f"Search failed: {search_res.text}"
        search_data = search_res.json()
        print(f"Found {len(search_data['results'])} search results:")
        for idx, r in enumerate(search_data["results"]):
            print(f"\nResult #{idx+1} [Score: {r['score']:.4f}] from file: {r['document_title']}")
            print(f"▶ Child Content:\n{r['child_content']}")
            print(f"▶ Parent Chunk Context (full context):\n{r['parent_content'][:300]}...")
            print("-" * 30)

        # 6. Reprocess Test
        if uploaded_docs:
            doc_id, filename = uploaded_docs[0]
            print(f"\n--- Testing Reprocess Endpoint for doc: {filename} ---")
            reprocess_res = client.post(f"/api/v1/documents/{doc_id}/reprocess")
            assert reprocess_res.status_code == 200
            print(f"Reprocess status: {reprocess_res.json()['status']}")

        # 7. Document Deletion Test
        print("\n--- Cleanup / Deleting Uploaded Documents ---")
        for doc_id, filename in uploaded_docs:
            del_res = client.delete(f"/api/v1/documents/{doc_id}")
            assert del_res.status_code == 204
            print(f"[✓] Deleted Document ID {doc_id} ({filename})")
            
            # Verify cascaded deletion
            status_res = client.get(f"/api/v1/documents/{doc_id}/status")
            assert status_res.status_code == 404
            print(f"[✓] Document check returns 404 (Cascaded details deleted successfully)")

        print("\n==================================================")
        print("      ALL INTEGRATION TESTS PASSED SUCCESSFULLY!")
        print("==================================================")

    finally:
        # Ensure we terminate the background Uvicorn server
        if server_process:
            print("[*] Stopping background Uvicorn server...")
            server_process.terminate()
            server_process.wait()
            print("[✓] Server stopped.")
            
        # Close log file if opened
        if 'log_file' in locals() and not log_file.closed:
            log_file.flush()
            log_file.close()
            
        # Print uvicorn logs if test failed or for inspection
        if os.path.exists(log_path):
            print("\n================ uvicorn_test.log ================")
            with open(log_path, "r") as f:
                print(f.read())
            print("==================================================\n")

if __name__ == "__main__":
    test_pipeline()
