import os
import uuid
import gradio as gr
from dotenv import load_dotenv
from datetime import datetime
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.message import add_messages
from buildmore_agent.graph import build_graph
from buildmore_agent.llm_client import get_openai_client, langfuse_handler

# Load environment & compile LangGraph agent
load_dotenv()
graph = build_graph()


def process_query(message, state):
    # Retrieve messages list from state, and append the new HumanMessage
    messages_list = list(state.get("messages", []))
    new_user_msg = HumanMessage(content=message)
    messages_list.append(new_user_msg)
    
    # Save the updated user messages list to session state immediately
    state["messages"] = messages_list

    # Build LangGraph input state
    graph_state = {
        "messages": messages_list,
        "history_summary": state.get("history_summary", ""),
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

    tool_logs = ""
    final_response = ""
    current_node = None
    is_streaming_node_msg = False

    # Generate unique thread_id per session for memory context compatibility
    if "thread_id" not in state:
        state["thread_id"] = str(uuid.uuid4())

    config = {
        "configurable": {"thread_id": state["thread_id"]}
    }
    if langfuse_handler:
        config["callbacks"] = [langfuse_handler]

    try:
        # Stream both messages (for token streaming) and updates (for node execution results)
        for stream_type, event in graph.stream(graph_state, config=config, stream_mode=["messages", "updates"]):
            if stream_type == "messages":
                chunk, metadata = event
                node = metadata.get("langgraph_node")

                # Stream final response tokens
                if node == "synthesizer":
                    if isinstance(chunk, AIMessage) and chunk.content:
                        content_val = chunk.content
                        if isinstance(content_val, list) and len(content_val) > 0 and isinstance(content_val[0], dict):
                            content_str = str(
                                content_val[0].get("text", content_val))
                        else:
                            content_str = str(content_val)

                        final_response += content_str
                        yield final_response, tool_logs

            elif stream_type == "updates":
                for node_name, node_output in event.items():
                    # Handle node change logging similarly to reference code
                    if node_name != current_node:
                        if is_streaming_node_msg:
                            tool_logs += "\n\n"
                            is_streaming_node_msg = False
                        current_node = node_name
                        tool_logs += f"### 🔄 **Executing Node:** `{node_name}`\n\n"
                        yield final_response, tool_logs

                    if node_name == "analyzer":
                        rewritten = node_output.get("rewritten_query", "")
                        next_agents = node_output.get("next_agents") or []
                        routed_str = ", ".join([a.replace("_agent", "").upper(
                        ) for a in next_agents]) if next_agents else "Không cần sub-agent"
                        metrics = node_output.get("node_metrics") or []

                        tool_logs += f"🔍 **Phân tích & Định Tuyến**:\n"
                        tool_logs += f"- Yêu cầu độc lập: *\"{rewritten}\"*\n"
                        tool_logs += f"- Phân bổ Sub-agent: `{routed_str}`\n\n"
                        if metrics:
                            tool_logs += f"📊 **Hiệu năng:** {metrics[-1]['duration']}s | In: {metrics[-1]['input_tokens']} | Out: {metrics[-1]['output_tokens']}\n\n"
                        tool_logs += "---\n\n"
                        yield final_response, tool_logs

                    elif node_name in ["personnel_worker", "safety_worker", "rag_worker"]:
                        agent_name = node_name.replace("_worker", "").upper()
                        metrics = node_output.get("node_metrics") or []

                        results = node_output.get("agent_results") or []
                        for r in results:
                            tool_logs += f"🛠️ **Sub-agent {agent_name}** đã gọi tool thành công:\n"
                            tool_logs += f"```text\n{r['data']}\n```\n"
                        if metrics:
                            tool_logs += f"📊 **Hiệu năng:** {metrics[-1]['duration']}s | In: {metrics[-1]['input_tokens']} | Out: {metrics[-1]['output_tokens']}\n\n"
                        tool_logs += "---\n\n"
                        yield final_response, tool_logs

                    elif node_name == "synthesizer":
                        metrics = node_output.get("node_metrics") or []
                        tool_logs += f"📊 **Thống kê hiệu năng (Node Metrics):**\n"
                        for m in metrics:
                            tool_logs += f"- **{m['node']}**: {m['duration']}s | Input: {m['input_tokens']} | Output: {m['output_tokens']}\n"
                        tool_logs += "\n---\n\n"
                        yield final_response, tool_logs

                    for key, val in node_output.items():
                        if key == "history_summary":
                            state["history_summary"] = val
                        elif key == "messages":
                            state["messages"] = add_messages(state.get("messages", []), val)
    except Exception as e:
        yield f"Error during processing: {str(e)}", tool_logs


def handle_audio(audio_path):
    if audio_path is None:
        return ""
    try:
        print(f"[Gradio] Processing audio from: {audio_path}")
        client = get_openai_client()
        with open(audio_path, "rb") as audio_file:
            transcription = client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file
            )
        print(f"[Gradio] Transcribed text: {transcription.text}")
        return transcription.text
    except Exception as e:
        print(f"[Gradio] Error processing audio: {e}")
        return f"Error transcribing audio: {str(e)}"


def user_input(user_message, chat_history):
    if not user_message:
        return "", chat_history
    chat_history.append({"role": "user", "content": user_message})
    return "", chat_history


THINKING_HTML = """<div class="thinking-loader"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>"""


def bot_response(chat_history, state):
    if not chat_history or chat_history[-1]["role"] != "user":
        yield chat_history, "", state
        return

    user_message = chat_history[-1]["content"]

    if not isinstance(state, dict):
        state = {"history_summary": ""}

    # Append the assistant message with the CSS bouncing spinner immediately to preserve thinking effect
    chat_history.append({"role": "assistant", "content": THINKING_HTML})
    yield chat_history, "", state

    for response, tool_logs in process_query(user_message, state):
        if response:
            chat_history[-1]["content"] = response
        else:
            chat_history[-1]["content"] = THINKING_HTML

        yield chat_history, tool_logs, state

    # Fallback in case the execution finished without generating any response
    if chat_history[-1]["content"] == THINKING_HTML:
        chat_history[-1]["content"] = "⚠️ *Quá trình xử lý hoàn tất nhưng không có phản hồi từ LLM.*"
        yield chat_history, tool_logs, state


def clear_session():
    # Return empty chatbot, empty tool logs, and a fresh state dict with new thread_id
    return [], "", {"history_summary": "", "messages": [], "thread_id": str(uuid.uuid4())}


# Use custom CSS to enable scrolling for the Markdown component and style the thinking animation
css = """
.markdown-container {
    height: 500px;
    overflow-y: auto;
    padding: 15px;
    border: 1px solid var(--border-color-primary);
    border-radius: var(--container-radius);
    background: var(--background-fill-secondary);
}
.thinking-loader {
    display: flex;
    gap: 6px;
    align-items: center;
    padding: 4px 8px;
    width: fit-content;
}
.thinking-loader .dot {
    width: 8px;
    height: 8px;
    background-color: var(--body-text-color);
    opacity: 0.4;
    border-radius: 50%;
    animation: thinking-bounce 1.4s infinite ease-in-out both;
}
.thinking-loader .dot:nth-child(1) {
    animation-delay: -0.32s;
}
.thinking-loader .dot:nth-child(2) {
    animation-delay: -0.16s;
}
@keyframes thinking-bounce {
    0%, 80%, 100% { 
        transform: scale(0.6);
        opacity: 0.2;
    } 40% { 
        transform: scale(1.2);
        opacity: 1;
    }
}
"""

with gr.Blocks(title="BuildMore AI Demo") as demo:
    # Use gr.State to maintain session state
    state = gr.State(value={"history_summary": "", "messages": [],
                     "thread_id": str(uuid.uuid4())})

    gr.Markdown("# 🏗️ BuildMore Construction AI")

    with gr.Row():
        with gr.Column(scale=2):
            chatbot = gr.Chatbot(label="Chat with Agent", height=500)
            msg = gr.Textbox(label="Enter your question",
                             placeholder="Type your message and press Enter...")
            audio_input = gr.Audio(
                sources=["microphone"], type="filepath", label="Or speak your question")
            with gr.Row():
                submit_btn = gr.Button("Submit", variant="primary")
                clear_btn = gr.ClearButton(
                    [msg, chatbot], value="Clear History")

        with gr.Column(scale=1):
            gr.Markdown("### 🛠️ Tool Calls")
            tool_output = gr.Markdown(
                elem_classes=["markdown-container"]
            )

    # Register events for Audio
    audio_input.stop_recording(
        handle_audio, inputs=[audio_input], outputs=[msg]
    ).then(
        user_input, [msg, chatbot], [msg, chatbot], queue=False
    ).then(
        bot_response, [chatbot, state], [chatbot, tool_output, state]
    )

    audio_input.upload(
        handle_audio, inputs=[audio_input], outputs=[msg]
    ).then(
        user_input, [msg, chatbot], [msg, chatbot], queue=False
    ).then(
        bot_response, [chatbot, state], [chatbot, tool_output, state]
    )

    # Register events for Text
    msg.submit(
        user_input, [msg, chatbot], [msg, chatbot], queue=False
    ).then(
        bot_response, [chatbot, state], [chatbot, tool_output, state]
    )
    submit_btn.click(
        user_input, [msg, chatbot], [msg, chatbot], queue=False
    ).then(
        bot_response, [chatbot, state], [chatbot, tool_output, state]
    )

    # Register events for Clear History
    clear_btn.click(
        fn=clear_session,
        inputs=None,
        outputs=[chatbot, tool_output, state],
        queue=False
    )

if __name__ == "__main__":
    # Matches reference file's launch config
    demo.launch(server_name="0.0.0.0", server_port=7860,
                theme=gr.themes.Soft(), share=True, css=css)
