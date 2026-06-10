import os
import sys
import time
from datetime import datetime
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.message import add_messages

# Ensure buildmore_agent package can be imported
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from buildmore_agent.graph import build_graph
from buildmore_agent.llm_client import langfuse_handler

def print_separator(char="=", length=70):
    print(f"\033[94m{char * length}\033[0m")

def print_premium_header(title):
    print_separator()
    print(f" \033[1;95m🚀 {title.upper()} 🚀\033[0m")
    print_separator()

async def main():
    # Load .env file
    load_dotenv()
    
    # Verify OpenAI key is loaded
    if not os.getenv("OPENAI_API_KEY"):
        print("\033[91m⚠️  ERROR: OPENAI_API_KEY not found in environment or .env file.\033[0m")
        print("\033[93mPlease configure the API key in the .env file in the project root.\033[0m")
        return
        
    print_premium_header("BUILDMORE AI AGENT CLIENT (LANGGRAPH CORE)")
    print("\033[92m[✓] System Initialized successfully.\033[0m")
    print("Welcome! Type your message to chat with BuildMore. Type 'exit' to quit.\n")
    
    # Compile the Graph
    print("\033[90mCompiling StateGraph...\033[0m")
    graph = build_graph()
    print("\033[92m[✓] StateGraph compiled successfully.\033[0m")
    print_separator(char="-")
    
    # Initialize Persistent Conversation State
    state = {
        "messages": [],
        "history_summary": "",
        "rewritten_query": "",
        "next_agents": [],
        "agent_results": [],
        "input_tokens": 0,
        "output_tokens": 0,
        "tool_call_count": 0,
        "node_metrics": [],
        "current_date": datetime.now().strftime("%Y-%m-%d"),
        "audio_path": ""
    }
    
    # Initialize Session-level Accumulated Metrics
    session_input_tokens = 0
    session_output_tokens = 0
    session_tool_calls = 0
    session_duration = 0.0
    
    while True:
        try:
            # Prompt user for input
            user_input = input("\033[1;96mYou > \033[0m").strip()
            if not user_input:
                continue
            if user_input.lower() in ["exit", "quit", "q"]:
                print_separator(char="-")
                print("\033[95mThank you for using BuildMore AI Agent. Goodbye!\033[0m")
                break
                    
            # Append new user message to state messages list to maintain full chat history
            state["messages"].append(HumanMessage(content=user_input))
            # Reset intermediate variables for this new turn (not accumulative ones)
            state["next_agents"] = []
            state["agent_results"] = []
            state["node_metrics"] = []
            state["audio_path"] = audio_path
            
            # Reset metrics in the state for the new turn so they don't carry over
            state["input_tokens"] = 0
            state["output_tokens"] = 0
            state["tool_call_count"] = 0
            
            print("\033[90mAgent processing your request...\033[0m")
            
            # Execute agent run via streaming updates
            start_time = time.time()
            config = {"callbacks": [langfuse_handler]} if langfuse_handler else {}
            
            current_state = state.copy()
            
            async for event in graph.astream(state, config=config, stream_mode="updates"):
                for node_name, node_output in event.items():
                    print_separator(char="-", length=70)
                    print(f"\033[1;35m[Node Completed: {node_name.upper()}]\033[0m")
                    
                    if node_name == "analyzer":
                        print(f"  • \033[1;33mStandalone Query:\033[0m {node_output.get('rewritten_query')}")
                        print(f"  • \033[1;33mRouted Experts:\033[0m {node_output.get('next_agents') or '[] (Direct Response)'}")
                    elif node_name in ["personnel_worker", "doc_worker", "rag_worker"]:
                        results = node_output.get("agent_results") or []
                        for r in results:
                            print(f"  • \033[1;32mExpert Result ({r['agent'].upper()}):\033[0m {r['data']}")
                    elif node_name == "synthesizer":
                        # Final synthesizer response was streamed directly during node execution
                        pass
                        
                    # Replicate Reducers
                    for key, val in node_output.items():
                        if key == "messages":
                            current_state["messages"] = add_messages(current_state.get("messages", []), val)
                        elif key == "agent_results":
                            current_state["agent_results"] = list(current_state.get("agent_results", [])) + list(val)
                        elif key == "node_metrics":
                            current_state["node_metrics"] = list(current_state.get("node_metrics", [])) + list(val)
                        elif key in ["input_tokens", "output_tokens", "tool_call_count"]:
                            current_state[key] = current_state.get(key, 0) + val
                        else:
                            current_state[key] = val
                            
            result = current_state
            turn_duration = time.time() - start_time
            
            # Extract turn metrics
            turn_input_tokens = result.get("input_tokens", 0)
            turn_output_tokens = result.get("output_tokens", 0)
            turn_tool_calls = result.get("tool_call_count", 0)
            
            # Accumulate session metrics
            session_input_tokens += turn_input_tokens
            session_output_tokens += turn_output_tokens
            session_tool_calls += turn_tool_calls
            session_duration += turn_duration
            
            # Update overall accumulated state
            state["history_summary"] = result.get("history_summary", "")
            state["rewritten_query"] = result.get("rewritten_query", "")
            state["messages"] = result.get("messages", [])
            
            # Display processing summary
            print_separator(char="-")
            print("\033[90m[✓] Processing complete.\033[0m")
            print_separator(char="-")
            
            # Print performance metrics
            print_separator(char=".")
            print("\033[1;95m📊 TURN TOKEN & RESPONSE TIME BREAKDOWN LOG:\033[0m")
            node_metrics_list = result.get("node_metrics", [])
            for item in node_metrics_list:
                node_name = item.get("node", "Unknown")
                in_tok = item.get("input_tokens", 0)
                out_tok = item.get("output_tokens", 0)
                tot_tok = in_tok + out_tok
                dur = item.get("duration", 0.0)
                print(f"  • \033[1;96m{node_name:<25}\033[0m | Input: \033[92m{in_tok:<5}\033[0m | Output: \033[92m{out_tok:<5}\033[0m | Total: \033[93m{tot_tok:<5}\033[0m | Time: \033[95m{dur:.2f}s\033[0m")
            
            print_separator(char="-")
            print(f"\033[1;93m📊 TURN GRAND TOTALS\033[0m | Input: {turn_input_tokens:<6} | Output: {turn_output_tokens:<6} | Tool Executions: {turn_tool_calls:<3} | Time: \033[95m{turn_duration:.2f}s\033[0m")
            print(f"\033[1;90m📈 SESSION CUMULATIVE\033[0m| Input: {session_input_tokens:<6} | Output: {session_output_tokens:<6} | Tool Executions: {session_tool_calls:<3} | Time: \033[95m{session_duration:.2f}s\033[0m")
            print_separator()
            print()
            
        except KeyboardInterrupt:
            print("\nExiting...")
            break
        except Exception as e:
            print(f"\n\033[91m⚠️  System Encountered an Error: {str(e)}\033[0m")
            print_separator()
            print()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
