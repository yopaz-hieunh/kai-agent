import os
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logging.getLogger("rag_pipeline").setLevel(logging.INFO)

# Load env variables before importing settings
load_dotenv()

from rag_pipeline.api.documents import router as documents_router
from rag_pipeline.api.search import router as search_router

# Initialize FastAPI application
app = FastAPI(
    title="RAG Knowledge Processing Pipeline",
    description="FastAPI service for document parsing, chunking, embedding, and similarity search.",
    version="0.1.0"
)

# Set up CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers directly
app.include_router(documents_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1")

# Health check endpoint
@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "service": "rag_pipeline",
        "environment": os.getenv("ENV", "development")
    }

if __name__ == "__main__":
    import uvicorn
    # Local dev server run command
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
