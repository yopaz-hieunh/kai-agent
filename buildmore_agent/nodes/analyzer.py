from ..llm_client import get_openai_client
import time
import os
from pydantic import BaseModel, Field
from typing import List
from langchain_core.messages import SystemMessage, HumanMessage
from buildmore_agent.llm_client import llm
from buildmore_agent.prompts import ANALYZER_PROMPT
from buildmore_agent.state import AgentState
from datetime import datetime
from langchain_core.runnables import RunnableConfig


class AnalyzerOutput(BaseModel):
    history_summary: str = Field(
        description="Updated concise summary of the conversation context so far."
    )
    rewritten_query: str = Field(
        description="Standalone, clear query rewritten from the user's latest query, retaining relevant entities."
    )
    next_agents: List[str] = Field(
        description="List of required expert agents. Choose from: 'personnel_agent', 'safety_agent', 'rag_agent'. Return an empty list [] if only general conversation or greeting."
    )


def analyzer_node(state: AgentState, config: RunnableConfig = None):
    # Determine current date
    current_date = state.get(
        "current_date") or datetime.now().strftime("%Y-%m-%d")

    # 🎙️ Audio Transcription Handling
    audio_path = state.get("audio_path")
    messages_list = list(state.get("messages", []))

    transcription_text = None
    transcription_duration = 0.0
    additional_metrics = []

    if audio_path and os.path.exists(audio_path):
        print(f"\n\033[1;33m🎙️  [Audio Input Detected]: {audio_path}\033[0m")
        print("\033[90mTranscribing audio via OpenAI Whisper (STT)...\033[0m")

        start_transcribe = time.time()
        try:
            client = get_openai_client()
            with open(audio_path, "rb") as audio_file:
                transcription = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file
                )
            transcription_text = transcription.text
            transcription_duration = time.time() - start_transcribe
            print(
                f"\033[1;92m✨ [Audio Transcribed]:\033[0m \"{transcription_text}\"")

            # Record STT metric
            additional_metrics.append({
                "node": "OpenAI Whisper STT",
                "input_tokens": 0,
                "output_tokens": 0,
                "duration": round(transcription_duration, 2)
            })
        except Exception as e:
            print(f"\033[91m⚠️ Audio transcription failed: {str(e)}\033[0m")

    # Update messages in state if transcribed successfully
    if transcription_text:
        messages_list.append(HumanMessage(content=transcription_text))

    # Extract the latest user query to be rewritten
    latest_query = ""
    if messages_list:
        for msg in reversed(messages_list):
            if msg.type == "human" or isinstance(msg, HumanMessage):
                latest_query = msg.content
                break
        if not latest_query:
            latest_query = messages_list[-1].content

    # Format ANALYZER_PROMPT
    system_content = ANALYZER_PROMPT.format(
        history_summary=state.get("history_summary") or "None",
        current_date=current_date,
        latest_query=latest_query
    )

    # Bind structured output with raw response to capture metrics
    structured_llm = llm.with_structured_output(
        AnalyzerOutput, include_raw=True)

    # Apply sliding window: only send the 10 most recent messages to the LLM for context
    sliding_messages = messages_list[-10:] if len(
        messages_list) > 10 else messages_list

    # Prepend Analyzer SystemMessage to the sliding window of conversation messages
    messages = [SystemMessage(content=system_content)] + sliding_messages

    start_time = time.time()
    response = structured_llm.invoke(messages, config=config)
    duration = time.time() - start_time

    parsed = response["parsed"]
    raw = response["raw"]

    # Extract usage metrics
    usage = getattr(raw, "usage_metadata", None) or {}
    input_tokens = usage.get("input_tokens", 0)
    output_tokens = usage.get("output_tokens", 0)

    return {
        "history_summary": parsed.history_summary,
        "rewritten_query": parsed.rewritten_query,
        "next_agents": parsed.next_agents,
        "current_date": current_date,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "node_metrics": additional_metrics + [{
            "node": "Analyzer (Prep & Route)",
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "duration": round(duration, 2)
        }],
        # Trả về tin nhắn mới nếu có dịch âm thanh, ngược lại trả về danh sách rỗng để tránh trùng lặp tin nhắn
        "messages": [messages_list[-1]] if transcription_text else []
    }
