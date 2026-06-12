import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from langchain_core.messages import AIMessage, SystemMessage, HumanMessage
from langgraph.graph import END

from buildmore_agent.tools.rag import find_faq_match, search_construction_standards
from buildmore_agent.nodes.analyzer import analyzer_node
from buildmore_agent.graph import continue_to_workers

@pytest.mark.asyncio
async def test_find_faq_match_found():
    # Mock database session and query result
    mock_db = AsyncMock()
    mock_result = MagicMock()
    
    # Simulate finding a FAQ match with similarity score 0.92
    mock_faq = MagicMock()
    mock_faq.question = "Hỏi về an toàn lao động?"
    mock_faq.answer = "Phải đeo đồ bảo hộ đầy đủ."
    mock_faq.score = 0.92
    
    mock_result.first.return_value = mock_faq
    mock_db.execute.return_value = mock_result
    
    # Mock async_session_factory context manager to return mock_db
    class MockSessionContext:
        async def __aenter__(self):
            return mock_db
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass
            
    with patch("buildmore_agent.tools.rag.async_session_factory", return_value=MockSessionContext()), \
         patch("rag_pipeline.services.embedding_service.EmbeddingService.embed_single", new_callable=AsyncMock) as mock_embed:
         
        mock_embed.return_value = [0.1] * 1536
        
        # Call standalone find function
        res = await find_faq_match("Hỏi về an toàn lao động?")
        
        assert res is not None
        assert res["answer"] == "Phải đeo đồ bảo hộ đầy đủ."
        assert res["score"] == 0.92
        assert mock_db.execute.called

@pytest.mark.asyncio
async def test_analyzer_node_faq_bypass():
    state = {
        "messages": [HumanMessage(content="Câu hỏi giàn giáo")],
        "history_summary": "",
        "rewritten_query": "",
        "next_agents": [],
        "agent_results": [],
        "input_tokens": 0,
        "output_tokens": 0,
        "tool_call_count": 0,
        "node_metrics": [],
        "current_date": "2026-06-10",
        "audio_path": ""
    }
    
    # Mock LLM response for query routing
    mock_analyzer_response = {
        "parsed": MagicMock(
            history_summary="Summary of history",
            rewritten_query="Câu hỏi giàn giáo",
            next_agents=["rag_agent"]
        ),
        "raw": MagicMock(usage_metadata={"input_tokens": 10, "output_tokens": 20})
    }
    mock_analyzer_llm = MagicMock()
    mock_analyzer_llm.ainvoke = AsyncMock(return_value=mock_analyzer_response)
    
    # Mock FAQ match
    mock_faq_match = {
        "question": "Câu hỏi giàn giáo",
        "answer": "Câu trả lời FAQ về giàn giáo.",
        "score": 0.90
    }
    
    # Mock suggest messages LLM call
    mock_suggest_response = {
        "parsed": MagicMock(suggest_messages=["Câu hỏi gợi ý 1", "Câu hỏi gợi ý 2"]),
        "raw": MagicMock(usage_metadata={"input_tokens": 5, "output_tokens": 8})
    }
    mock_suggest_llm = MagicMock()
    mock_suggest_llm.ainvoke = AsyncMock(return_value=mock_suggest_response)
    
    # We mock llm.with_structured_output to return different mocks depending on target class
    def mock_with_structured_output(cls, include_raw=True):
        from buildmore_agent.nodes.analyzer import AnalyzerOutput
        from buildmore_agent.nodes.synthesizer import SuggestOutput
        if cls.__name__ == "AnalyzerOutput":
            return mock_analyzer_llm
        elif cls.__name__ == "SuggestOutput":
            return mock_suggest_llm
        return MagicMock()
        
    with patch("buildmore_agent.nodes.analyzer.llm") as mock_llm, \
         patch("buildmore_agent.tools.rag.find_faq_match", new_callable=AsyncMock) as mock_faq_fn:
         
        mock_llm.with_structured_output.side_effect = mock_with_structured_output
        mock_faq_fn.return_value = mock_faq_match
        
        # Call analyzer node
        res = await analyzer_node(state)
        
        # Verify it routes to no workers
        assert res["next_agents"] == []
        assert res["faq_match"] == mock_faq_match
        assert res["suggest_messages"] == ["Câu hỏi gợi ý 1", "Câu hỏi gợi ý 2"]
        
        # Verify message output contains AIMessage with FAQ answer
        assert len(res["messages"]) == 1
        assert isinstance(res["messages"][0], AIMessage)
        assert res["messages"][0].content == "Câu trả lời FAQ về giàn giáo."

def test_continue_to_workers_faq_match():
    # If faq_match is in state, route to END
    state = {
        "faq_match": {"question": "q", "answer": "a", "score": 0.9},
        "next_agents": ["rag_agent"]
    }
    res = continue_to_workers(state)
    assert res == END
    
    # If no faq_match, route normally
    state_normal = {
        "faq_match": None,
        "next_agents": ["rag_agent"]
    }
    res_normal = continue_to_workers(state_normal)
    assert len(res_normal) == 1
    assert res_normal[0].node == "rag_worker"
