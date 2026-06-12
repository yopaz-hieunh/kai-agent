from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from buildmore_agent.state import AgentState
from buildmore_agent.nodes import (
    analyzer_node,
    run_personnel_worker,
    run_doc_worker,
    run_rag_worker,
    synthesizer_node
)

# Hàm định tuyến động (Dynamic Fan-out)
def continue_to_workers(state: AgentState):
    """Đọc mảng next_agents và phân tán (Send) công việc đến các Node tương ứng."""
    # Nếu khớp FAQ từ Analyzer, đi thẳng tới END
    if state.get("faq_match"):
        return END
        
    agents = state.get("next_agents", [])
    
    # Nếu mảng rỗng (câu hỏi xã giao), đi thẳng tới Synthesizer
    if not agents:
        return "synthesizer"
    
    # Chạy song song (Fan-out) các agent được yêu cầu
    sends = []
    for agent_name in agents:
        if agent_name == "personnel_agent":
            sends.append(Send("personnel_worker", state))
        elif agent_name == "doc_agent":
            sends.append(Send("doc_worker", state))
        elif agent_name == "rag_agent":
            sends.append(Send("rag_worker", state))
            
    return sends

def build_graph():
    workflow = StateGraph(AgentState)
    
    # Thêm Nodes
    workflow.add_node("analyzer", analyzer_node)
    workflow.add_node("personnel_worker", run_personnel_worker)
    workflow.add_node("doc_worker", run_doc_worker)
    workflow.add_node("rag_worker", run_rag_worker)
    workflow.add_node("synthesizer", synthesizer_node)
    
    # Thiết lập Edges (Luồng)
    workflow.add_edge(START, "analyzer")
    
    # Conditional Edges từ Analyzer để tạo Fan-out
    workflow.add_conditional_edges(
        "analyzer",
        continue_to_workers,
        ["personnel_worker", "doc_worker", "rag_worker", "synthesizer", END]
    )
    
    # Fan-in: Các workers chạy xong đều hội tụ về Synthesizer
    workflow.add_edge("personnel_worker", "synthesizer")
    workflow.add_edge("doc_worker", "synthesizer")
    workflow.add_edge("rag_worker", "synthesizer")
    
    # Kết thúc
    workflow.add_edge("synthesizer", END)
    
    return workflow.compile()
