import time
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from buildmore_agent.llm_client import llm
from buildmore_agent.prompts import WORKER_PERSONNEL_PROMPT, WORKER_DOC_PROMPT, WORKER_RAG_PROMPT
from buildmore_agent.state import AgentState
from buildmore_agent.tools import personnel_tools, doc_tools, rag_tools

async def run_personnel_worker(state: AgentState, config: RunnableConfig = None):
    query = state.get("rewritten_query") or ""
    
    start_time = time.time()
    
    # Direct tool binding
    llm_with_tools = llm.bind_tools(personnel_tools)
    
    messages = [
        SystemMessage(content=WORKER_PERSONNEL_PROMPT),
        HumanMessage(content=query)
    ]
    
    response = await llm_with_tools.ainvoke(messages, config=config)
    
    # Execute selected tool(s)
    tool_results = []
    tool_call_count = len(response.tool_calls)
    
    if response.tool_calls:
        tool_map = {tool.name: tool for tool in personnel_tools}
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            if tool_name in tool_map:
                try:
                    tool_result = await tool_map[tool_name].ainvoke(tool_args)
                    tool_results.append(str(tool_result))
                except Exception as e:
                    tool_results.append(f"Error executing tool {tool_name}: {str(e)}")
            else:
                tool_results.append(f"Tool '{tool_name}' not found.")
        final_content = "\n".join(tool_results)
    else:
        final_content = response.content
        
    duration = time.time() - start_time
    
    # Extract usage metrics
    usage = getattr(response, "usage_metadata", None) or {}
    input_tokens = usage.get("input_tokens", 0)
    output_tokens = usage.get("output_tokens", 0)
    
    return {
        "agent_results": [{"agent": "personnel", "data": final_content}],
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tool_call_count": tool_call_count,
        "node_metrics": [{
            "node": "Worker (Personnel)",
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "duration": round(duration, 2)
        }]
    }

async def run_doc_worker(state: AgentState, config: RunnableConfig = None):
    query = state.get("rewritten_query") or ""
    
    start_time = time.time()
    
    # Direct tool binding
    llm_with_tools = llm.bind_tools(doc_tools)
    
    messages = [
        SystemMessage(content=WORKER_DOC_PROMPT),
        HumanMessage(content=query)
    ]
    
    response = await llm_with_tools.ainvoke(messages, config=config)
    
    # Execute selected tool(s)
    tool_results = []
    tool_call_count = len(response.tool_calls)
    
    if response.tool_calls:
        tool_map = {tool.name: tool for tool in doc_tools}
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            if tool_name in tool_map:
                try:
                    tool_result = await tool_map[tool_name].ainvoke(tool_args)
                    tool_results.append(str(tool_result))
                except Exception as e:
                    tool_results.append(f"Error executing tool {tool_name}: {str(e)}")
            else:
                tool_results.append(f"Tool '{tool_name}' not found.")
        final_content = "\n".join(tool_results)
    else:
        final_content = response.content
        
    duration = time.time() - start_time
    
    # Extract usage metrics
    usage = getattr(response, "usage_metadata", None) or {}
    input_tokens = usage.get("input_tokens", 0)
    output_tokens = usage.get("output_tokens", 0)
    
    return {
        "agent_results": [{"agent": "doc", "data": final_content}],
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tool_call_count": tool_call_count,
        "node_metrics": [{
            "node": "Worker (Doc)",
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "duration": round(duration, 2)
        }]
    }

async def run_rag_worker(state: AgentState, config: RunnableConfig = None):
    query = state.get("rewritten_query") or ""
    
    start_time = time.time()
    
    # Direct tool binding
    llm_with_tools = llm.bind_tools(rag_tools)
    
    messages = [
        SystemMessage(content=WORKER_RAG_PROMPT),
        HumanMessage(content=query)
    ]
    
    response = await llm_with_tools.ainvoke(messages, config=config)
    
    # Execute selected tool(s)
    tool_results = []
    tool_call_count = len(response.tool_calls)
    
    if response.tool_calls:
        tool_map = {tool.name: tool for tool in rag_tools}
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            if tool_name in tool_map:
                try:
                    tool_result = await tool_map[tool_name].ainvoke(tool_args)
                    tool_results.append(str(tool_result))
                except Exception as e:
                    tool_results.append(f"Error executing tool {tool_name}: {str(e)}")
            else:
                tool_results.append(f"Tool '{tool_name}' not found.")
        final_content = "\n".join(tool_results)
    else:
        final_content = response.content
        
    duration = time.time() - start_time
    
    # Extract usage metrics
    usage = getattr(response, "usage_metadata", None) or {}
    input_tokens = usage.get("input_tokens", 0)
    output_tokens = usage.get("output_tokens", 0)
    
    return {
        "agent_results": [{"agent": "rag", "data": final_content}],
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tool_call_count": tool_call_count,
        "node_metrics": [{
            "node": "Worker (RAG)",
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "duration": round(duration, 2)
        }]
    }
