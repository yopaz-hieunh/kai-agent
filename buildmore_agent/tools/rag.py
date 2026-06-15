import logging
from typing import List
from pydantic import BaseModel, Field

from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage

from buildmore_agent.llm_client import llm
from buildmore_agent.prompts import RERANKER_PROMPT
from rag_pipeline.services.search_service import SearchService
from shared.database import async_session_factory

logger = logging.getLogger(__name__)

class DocumentRelevance(BaseModel):
    index: int = Field(description="The index of the document (0-based) as listed in the input.")
    relevance_score: float = Field(description="Relevance score from 0.0 to 10.0.")
    reason: str = Field(description="Brief reason for the assigned score.")

class RerankerOutput(BaseModel):
    scores: List[DocumentRelevance] = Field(description="List of document relevance scores.")

async def find_faq_match(query: str) -> dict | None:
    """Check the database to see if the user query matches a question in the FAQ table with similarity >= 0.85."""
    from rag_pipeline.models import Faq
    from rag_pipeline.services.embedding_service import EmbeddingService
    from sqlalchemy import select
    
    embedding_service = EmbeddingService()
    try:
        async with async_session_factory() as db:
            query_vector = await embedding_service.embed_single(query)
            if query_vector:
                cosine_dist = Faq.question_embedding.cosine_distance(query_vector)
                similarity = 1.0 - cosine_dist
                
                faq_stmt = (
                    select(Faq.question, Faq.answer, similarity.label("score"))
                    .where(Faq.is_deleted == False, Faq.question_embedding != None)
                    .order_by(cosine_dist)
                    .limit(1)
                )
                faq_res = await db.execute(faq_stmt)
                faq_match = faq_res.first()
                
                if faq_match and faq_match.score >= 0.85:
                    logger.info(f"[FAQ Match] Highly similar FAQ match found (score: {faq_match.score:.4f}): '{faq_match.question}'")
                    return {
                        "question": faq_match.question,
                        "answer": faq_match.answer,
                        "score": float(faq_match.score)
                    }
    except Exception as e:
        logger.error(f"[FAQ Match] Error checking FAQ database: {e}")
    return None

@tool
async def search_construction_standards(query: str) -> str:
    """Search the vector database for construction standards, regulations, and safety rules (e.g. work at height, scaffolding, PPE requirements)."""
    search_service = SearchService()
    
    # 2. Similarity Search on pgvector
    try:
        async with async_session_factory() as db:
            search_results = await search_service.search(query, top_k=20, db=db, threshold=0.3)
    except Exception as e:
        logger.error(f"[RAG Tool] Error searching database: {e}")
        search_results = []
        
    if not search_results:
        return "Không tìm thấy tài liệu liên quan"
        
    # 2. LLM Reranking
    documents_list = []
    for idx, doc in enumerate(search_results):
        documents_list.append(
            f"--- Document [{idx}] ---\n"
            f"Title: {doc.document_title}\n"
            f"Content: {doc.parent_content}\n"
        )
    documents_str = "\n".join(documents_list)
    
    system_prompt = RERANKER_PROMPT.format(query=query, documents=documents_str)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content="Hãy chấm điểm mức độ liên quan của các tài liệu trên.")
    ]
    
    structured_llm = llm.with_structured_output(RerankerOutput, include_raw=True)
    
    try:
        response = await structured_llm.ainvoke(messages)
        parsed = response["parsed"]
        
        # Map score back by document index
        scores_map = {item.index: item.relevance_score for item in parsed.scores}
        
        scored_results = []
        for idx, result in enumerate(search_results):
            llm_score = scores_map.get(idx, 0.0)
            scored_results.append((result, llm_score))
            
        # Sort descending by LLM relevance score
        scored_results.sort(key=lambda x: x[1], reverse=True)
        
        # Filter out documents below confidence threshold (score < 5.0)
        filtered_results = [res for res, score in scored_results if score >= 5.0]
        
        # If no documents are relevant, return "Không tìm thấy tài liệu liên quan"
        if not filtered_results:
            return "Không tìm thấy tài liệu liên quan"
        else:
            filtered_results = filtered_results[:5]
            
    except Exception as e:
        logger.error(f"[RAG Tool] Error during LLM reranking: {e}. Falling back to vector similarity ranking.")
        filtered_results = search_results[:5]
        
    # 3. Format context with citations
    context_parts = []
    for idx, doc in enumerate(filtered_results):
        context_parts.append(
            f"[{idx+1}] Tài liệu: {doc.document_title}\n"
            f"Nội dung: {doc.parent_content}\n"
            f"Độ tương đồng: {doc.score:.4f}"
        )
    return "\n\n".join(context_parts)

rag_tools = [
    search_construction_standards
]
