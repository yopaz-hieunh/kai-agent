import operator
from typing import Annotated, Any, Dict, List, Sequence, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    # Core Chat
    messages: Annotated[Sequence[BaseMessage], add_messages]
    history_summary: str
    rewritten_query: str
    
    # Suggest Messages
    suggest_messages: List[str]
    
    # Fan-out / Fan-in Routing
    next_agents: List[str] 
    agent_results: Annotated[List[Dict[str, Any]], operator.add] 
    
    # FAQ Match
    faq_match: Dict[str, Any]
    
    # Metrics (Cộng dồn từ các worker chạy song song)
    input_tokens: Annotated[int, operator.add]
    output_tokens: Annotated[int, operator.add]
    tool_call_count: Annotated[int, operator.add]
    node_metrics: Annotated[List[Dict[str, Any]], operator.add]
    
    # Context
    current_date: str
    audio_path: str
