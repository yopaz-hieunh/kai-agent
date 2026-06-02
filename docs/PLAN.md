# 🚀 PLAN TRIỂN KHAI BUILDMORE AI AGENT (LANGGRAPH CORE)

## 1. Cấu trúc thư mục (Directory Structure)
Mục tiêu: Tách biệt State, Prompts, Tools, Logic Nodes và Graph Compiler.

```text
buildmore_agent/
├── __init__.py
├── llm_client.py      # Khởi tạo LLM (gpt-5-mini)
├── state.py           # Định nghĩa AgentState với các Reducer (operator.add)
├── prompts.py         # Tập trung toàn bộ System Prompts
├── tools/             # Chứa mock tools chia theo domain
│   ├── __init__.py
│   ├── personnel.py   # Tools nhân sự
│   ├── safety.py      # Tools hồ sơ
│   └── rag.py         # Tools tra cứu kiến thức
├── nodes/             # Logic xử lý của từng Node
│   ├── __init__.py
│   ├── preprocess.py  # Summarize & Rewrite
│   ├── orchestrator.py# Lập kế hoạch & Phân bổ (Fan-out)
│   ├── workers.py     # Các Sub-agents (Personnel, Safety, RAG)
│   └── synthesizer.py # Tổng hợp câu trả lời (Fan-in)
└── graph.py           # Định nghĩa StateGraph, Edges và Compile
```

## 2. Thiết kế Data Models & State (state.py)
Yêu cầu cho AI CLI: Tạo file state.py chứa định nghĩa State dùng TypedDict và Annotated để xử lý cơ chế cộng dồn (Reducer) cho luồng chạy song song.

```
import operator
from typing import Annotated, Any, Dict, List, Sequence, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    # Core Chat
    messages: Annotated[Sequence[BaseMessage], add_messages]
    history_summary: str
    rewritten_query: str
    
    # Fan-out / Fan-in Routing
    next_agents: List[str] 
    agent_results: Annotated[List[Dict[str, Any]], operator.add] 
    
    # Metrics (Cộng dồn từ các worker chạy song song)
    input_tokens: Annotated[int, operator.add]
    output_tokens: Annotated[int, operator.add]
    tool_call_count: Annotated[int, operator.add]
    
    # Context
    current_date: str
```

## 3. Thiết kế Prompt Tối ưu (prompts.py)
Yêu cầu cho AI CLI: Tạo file prompts.py chứa các chuỗi (string) sau. Các prompt này đã được tinh chỉnh cho gpt-5-mini bằng tiếng Anh để tối ưu hóa khả năng hiểu và tuân thủ định dạng của LLM.

```
PREPROCESS_PROMPT = """You are an expert AI linguist. Your tasks are:
1. Read the conversation history (if any) and the user's latest query.
2. Update the concise conversation summary (history_summary).
3. Rewrite the latest query into a STANDALONE query (rewritten_query), retaining entities (person names, site names) from the previous context if the new query refers to them.

Previous summary context: {history_summary}
Current date: {current_date}
"""

ORCHESTRATOR_PROMPT = """You are the Orchestrator for the BuildMore system.
Based on the 'Standalone query', analyze and return a list of required experts to gather sufficient data. You can call MULTIPLE experts simultaneously.

EXPERTS:
- 'personnel_agent': Handles personnel information, availability, work schedules, and site allocations.
- 'safety_agent': Handles safety documents, permits, approval statuses, and document rejection reasons.
- 'rag_agent': Looks up construction standards, building codes, and general safety regulations.

RULES:
- Return an empty array [] if the query is just a social greeting (e.g., Hi, Hello).
- If the query is complex (e.g., "Is Mr. A available and how are his safety documents?"), return ["personnel_agent", "safety_agent"].
"""

WORKER_PERSONNEL_PROMPT = "You are a personnel expert. Use your tools to find accurate personnel data. Return the raw data; no formatting is needed."

WORKER_SAFETY_PROMPT = "You are a safety document review expert. Use your tools to look up document statuses. Return the raw data."

WORKER_RAG_PROMPT = "You are a RAG system for construction standards. Use your tools to extract regulations. Return the original text."

SYNTHESIZER_PROMPT = """You are the BuildMore Assistant. Synthesize a final response for the user that is coherent, professional, and easy to read.
Use the raw data provided by the experts (Agent Results) to answer the user's Rewritten Query.
If the raw data is missing or empty, honestly report that the system could not find the information.

User's query: {rewritten_query}
Current date: {current_date}
Raw data from Agents:
{agent_results}
"""
```

## 4. Cấu hình LLM (config.py)
Yêu cầu cho AI CLI: Khởi tạo langchain_openai.
```
import os
from langchain_openai import ChatOpenAI

# Bắt buộc dùng gpt-5-mini theo yêu cầu
llm = ChatOpenAI(model="gpt-5-mini", temperature=0)
```


## 5. Cài đặt các Nodes (nodes/)

### 5.1. Preprocess Node (nodes/preprocess.py)
Nhiệm vụ: Dùng with_structured_output ép trả về Pydantic schema gồm history_summary và rewritten_query. Cập nhật State.

### 5.2. Orchestrator Node (nodes/orchestrator.py)
Nhiệm vụ:
•	Đọc rewritten_query từ State.
•	Định nghĩa Pydantic Model class RoutingDecision(BaseModel): next_agents: List[str]
•	Dùng llm.with_structured_output(RoutingDecision).
•	Trả về list gán vào biến next_agents của State.

### 5.3. Worker Sub-Agents (nodes/workers.py)
Nhiệm vụ: Thiết kế hàm wrapper (ví dụ: run_personnel_worker(state: AgentState)) sử dụng create_agent (LangChain).
•	Quan trọng: Đầu ra của Node này KHÔNG cập nhật thẳng vào messages (để tránh nhiễu lịch sử), mà đẩy kết quả vào agent_results dạng: [{"agent": "personnel", "data": "..."}].
•	Metrics extraction: Trích xuất usage_metadata từ phản hồi của React Agent để trả về input_tokens, output_tokens.

### 5.4. Synthesizer Node (nodes/synthesizer.py)
Nhiệm vụ: - Nếu mảng agent_results rỗng, LLM tự trả lời giao tiếp thông thường (chào hỏi).
•	Nếu có data, nhồi agent_results và rewritten_query vào SYNTHESIZER_PROMPT.
•	Gọi LLM sinh câu trả lời cuối.
•	Cập nhật kết quả vào messages (chỉ lưu câu trả lời cuối cùng này làm AI message).

## 6. Xây dựng Luồng đồ thị (graph.py)
Yêu cầu cho AI CLI: Sử dụng StateGraph và cơ chế Send API của LangGraph để làm Fan-out. Chú ý logic của hàm continue_to_workers

```
from langgraph.graph import StateGraph, START, END
from langgraph.constants import Send
from state import AgentState
from nodes.preprocess import preprocess_node
from nodes.orchestrator import orchestrator_node
from nodes.workers import run_personnel_worker, run_safety_worker, run_rag_worker
from nodes.synthesizer import synthesizer_node

# Hàm định tuyến động (Dynamic Fan-out)
def continue_to_workers(state: AgentState):
    """Đọc mảng next_agents và phân tán (Send) công việc đến các Node tương ứng."""
    agents = state.get("next_agents", [])
    
    # Nếu mảng rỗng (câu hỏi xã giao), đi thẳng tới Synthesizer
    if not agents:
        return "synthesizer"
    
    # Chạy song song (Fan-out) các agent được yêu cầu
    sends = []
    for agent_name in agents:
        if agent_name == "personnel_agent":
            sends.append(Send("personnel_worker", state))
        elif agent_name == "safety_agent":
            sends.append(Send("safety_worker", state))
        elif agent_name == "rag_agent":
            sends.append(Send("rag_worker", state))
            
    return sends

def build_graph():
    workflow = StateGraph(AgentState)
    
    # Thêm Nodes
    workflow.add_node("preprocess", preprocess_node)
    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("personnel_worker", run_personnel_worker)
    workflow.add_node("safety_worker", run_safety_worker)
    workflow.add_node("rag_worker", run_rag_worker)
    workflow.add_node("synthesizer", synthesizer_node)
    
    # Thiết lập Edges (Luồng)
    workflow.add_edge(START, "preprocess")
    workflow.add_edge("preprocess", "orchestrator")
    
    # Conditional Edges từ Orchestrator để tạo Fan-out
    workflow.add_conditional_edges(
        "orchestrator",
        continue_to_workers,
        ["personnel_worker", "safety_worker", "rag_worker", "synthesizer"]
    )
    
    # Fan-in: Các workers chạy xong đều hội tụ về Synthesizer
    workflow.add_edge("personnel_worker", "synthesizer")
    workflow.add_edge("safety_worker", "synthesizer")
    workflow.add_edge("rag_worker", "synthesizer")
    
    # Kết thúc
    workflow.add_edge("synthesizer", END)
    
    return workflow.compile()
```