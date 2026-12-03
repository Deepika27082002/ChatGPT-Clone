from io import BytesIO
import os
from pathlib import Path
import re
import time
import uuid

import certifi
from dotenv import load_dotenv

load_dotenv()
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())

from google import genai
from google.genai import types
from gtts import gTTS
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain_core.runnables import RunnableConfig
from langsmith import traceable
from langsmith.utils import tracing_is_enabled
import streamlit as st
from streamlit.runtime.uploaded_file_manager import UploadedFile

from agent import ALLOWED_MODELS, DEFAULT_MODEL, get_agent
from database import (
    create_or_update_conversation,
    delete_conversation,
    get_chat_history,
    init_db,
    list_conversations,
    save_chat_message,
)
from rag import add_document_to_rag
from tools import set_current_thread_id

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
SUPPORTED_FILE_TYPES = ["pdf", "docx", "txt", "md", "py", "csv"]


def _extract_text(content: object) -> str:
    """Normalize LangChain message content into a plain string."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "".join(parts)
    return str(content)


def _clean_for_tts(text: str) -> str:
    """Strip common markdown syntax so spoken output sounds natural."""
    cleaned = re.sub(r"[`*_#>~]+", " ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


@traceable(name="transcribe_voice_input")
def _transcribe_audio(audio_bytes: bytes, mime_type: str, model_name: str) -> str:
    """Transcribe recorded voice input using Gemini."""
    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key) if api_key else genai.Client()
    response = client.models.generate_content(
        model=model_name,
        contents=[
            "Transcribe this spoken audio accurately. Return only the transcribed text.",
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
        ],
    )
    return (response.text or "").strip()


def _synthesize_speech(text: str) -> bytes | None:
    """Convert assistant text into MP3 bytes using gTTS."""
    spoken = _clean_for_tts(text)
    if not spoken:
        return None
    buf = BytesIO()
    tts = gTTS(text=spoken, lang="en")
    tts.write_to_fp(buf)
    buf.seek(0)
    return buf.read()


def _init_session_state() -> None:
    """Initialize Streamlit session state keys on first run."""
    init_db()
    if "thread_id" not in st.session_state:
        conversations = list_conversations()
        st.session_state.thread_id = (
            conversations[0].thread_id if conversations else str(uuid.uuid4())
        )
    if "selected_model" not in st.session_state:
        st.session_state.selected_model = DEFAULT_MODEL
    if "tts_cache" not in st.session_state:
        st.session_state.tts_cache = {}
    if "autoplay_key" not in st.session_state:
        st.session_state.autoplay_key = None


def _switch_thread(thread_id: str) -> None:
    """Activate a conversation thread and clear pending autoplay."""
    st.session_state.thread_id = thread_id
    st.session_state.autoplay_key = None
    set_current_thread_id(thread_id)


def _render_sidebar() -> tuple[str, bool]:
    """Render the ChatGPT-like sidebar for threads, model, and voice settings."""
    available_models = list(dict.fromkeys(ALLOWED_MODELS))
    if st.session_state.selected_model not in available_models:
        st.session_state.selected_model = available_models[0]

    with st.sidebar:
        st.title("ChatGPT Clone")

        if st.button("New Chat", icon="➕", type="secondary", width="stretch"):
            _switch_thread(str(uuid.uuid4()))
            st.rerun()

        selected_model = st.selectbox(
            "Model",
            options=available_models,
            index=available_models.index(st.session_state.selected_model),
        )
        st.session_state.selected_model = selected_model

        speak_replies = st.toggle("Voice replies (TTS)", value=True)

        if tracing_is_enabled():
            project = os.getenv("LANGSMITH_PROJECT", "default")
            st.caption(f"LangSmith: Connected (`{project}`)")
        else:
            st.caption("LangSmith: Off")

        st.divider()
        st.subheader("Threads")

        conversations = list_conversations()
        if not conversations:
            st.caption("No saved threads yet. Start chatting to create one.")
        else:
            for conv in conversations:
                is_active = conv.thread_id == st.session_state.thread_id
                col_title, col_delete = st.columns([5, 1])

                with col_title:
                    thread_label = conv.title or "New Chat"
                    if is_active:
                        thread_label = f"▸ {thread_label}"
                    if st.button(
                        thread_label,
                        key=f"thread_{conv.thread_id}",
                        type="secondary",
                        width="stretch",
                    ):
                        _switch_thread(conv.thread_id)
                        st.rerun()

                with col_delete:
                    if st.button(
                        "🗑️",
                        key=f"delete_{conv.thread_id}",
                        help="Delete thread",
                    ):
                        delete_conversation(conv.thread_id)
                        if is_active:
                            remaining = list_conversations()
                            next_id = (
                                remaining[0].thread_id
                                if remaining
                                else str(uuid.uuid4())
                            )
                            _switch_thread(next_id)
                        st.rerun()

    return selected_model, speak_replies


def _index_uploaded_files(files: list[UploadedFile], thread_id: str) -> None:
    """Save and index uploaded files into the active thread's RAG store."""
    for uploaded in files:
        safe_name = Path(uploaded.name).name
        dest_path = UPLOAD_DIR / f"{thread_id}_{safe_name}"
        dest_path.write_bytes(uploaded.getvalue())
        try:
            info = add_document_to_rag(str(dest_path), thread_id=thread_id)
            st.toast(f"Indexed {info['filename']} ({info['chunks']} chunks)")
        except Exception as exc:
            dest_path.unlink(missing_ok=True)
            st.error(f"Could not index {safe_name}: {exc}")


def _render_user_bubble(text: str) -> None:
    """Render a right-aligned blue user bubble sized to the question length."""
    max_line = max((len(line) for line in text.splitlines()), default=len(text))
    box_width = min(560, max(72, max_line * 9 + 40))
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.info(text, icon="", width=box_width)


def _render_messages(thread_id: str) -> list:
    """Render all persisted messages: user on right (blue), assistant full-width."""
    history = get_chat_history(thread_id)

    if not history:
        st.caption(
            "Ask anything below, attach documents (PDF, DOCX, TXT, MD, PY, CSV), "
            "or click the microphone icon to send a voice message."
        )
        return history

    for idx, msg in enumerate(history):
        msg_key = f"{thread_id}_{msg.id or idx}"
        if msg.role == "user":
            _render_user_bubble(msg.content)
            continue

        st.markdown(msg.content)

        cached_audio = st.session_state.tts_cache.get(msg_key)
        if cached_audio is not None:
            should_autoplay = st.session_state.autoplay_key == msg_key
            st.audio(
                cached_audio,
                format="audio/mp3",
                autoplay=should_autoplay,
            )
            if should_autoplay:
                st.session_state.autoplay_key = None
        elif st.button("🔊 Listen", key=f"listen_{msg_key}"):
            try:
                audio_bytes = _synthesize_speech(msg.content)
                if audio_bytes:
                    st.session_state.tts_cache[msg_key] = audio_bytes
                    st.session_state.autoplay_key = msg_key
                    st.rerun()
            except Exception as exc:
                st.warning(f"Voice playback unavailable: {exc}")

    return history


def _iter_tokens(text: str):
    """Split a streamed chunk into token-like pieces while preserving whitespace."""
    return re.findall(r"\S+\s*|\s+", text)


def _stream_agent_reply(
    agent,
    user_message: str,
    config: RunnableConfig,
    token_delay: float = 0.015,
):
    """Stream assistant tokens from LangGraph using stream_mode='messages'."""
    for chunk, metadata in agent.stream(
        {"messages": [HumanMessage(content=user_message)]},
        config=config,
        stream_mode="messages",
    ):
        if metadata.get("langgraph_node") != "chatbot":
            continue
        if isinstance(chunk, (AIMessage, AIMessageChunk)):
            text = _extract_text(chunk.content)
            if not text:
                continue
            tokens = _iter_tokens(text)
            for token in tokens:
                yield token
                if token_delay > 0 and len(tokens) > 1:
                    time.sleep(token_delay)


def main() -> None:
    st.set_page_config(page_title="ChatGPT Clone", page_icon="💬", layout="wide")
    _init_session_state()

    thread_id: str = st.session_state.thread_id
    set_current_thread_id(thread_id)

    selected_model, speak_replies = _render_sidebar()

    st.caption(f"Thread: `{thread_id}` • Model: `{selected_model}`")
    _render_messages(thread_id)

    prompt = st.chat_input(
        "Message ChatGPT Clone...",
        accept_file="multiple",
        file_type=SUPPORTED_FILE_TYPES,
        accept_audio=True,
    )

    if not prompt:
        return

    if isinstance(prompt, str):
        text_part = prompt.strip()
        uploaded_files: list[UploadedFile] = []
        audio_part: UploadedFile | None = None
    else:
        text_part = (prompt.text or "").strip()
        uploaded_files = prompt.files
        audio_part = prompt.audio

    if uploaded_files:
        _index_uploaded_files(uploaded_files, thread_id)

    transcript = ""
    if audio_part is not None:
        with st.spinner("Transcribing voice message..."):
            try:
                transcript = _transcribe_audio(
                    audio_part.read(),
                    audio_part.type or "audio/wav",
                    selected_model,
                )
            except Exception as exc:
                st.error(f"Voice transcription failed: {exc}")
                return

    user_message = "\n\n".join(part for part in (text_part, transcript) if part).strip()
    if not user_message:
        if uploaded_files:
            st.rerun()
        return

    _render_user_bubble(user_message)

    create_or_update_conversation(thread_id, first_message=user_message)
    save_chat_message(thread_id, "user", user_message)
    set_current_thread_id(thread_id)

    agent = get_agent(selected_model)
    config: RunnableConfig = {
        "configurable": {"thread_id": thread_id},
        "run_name": "chatgpt_clone_chat",
        "tags": [f"model:{selected_model}", "streamlit"],
        "metadata": {
            "thread_id": thread_id,
            "model": selected_model,
        },
    }
    streamed = st.write_stream(
        _stream_agent_reply(agent, user_message, config),
        cursor="▌",
    )
    reply = streamed if isinstance(streamed, str) else "".join(map(str, streamed))

    save_chat_message(thread_id, "assistant", reply)

    if speak_replies:
        updated_history = get_chat_history(thread_id)
        if updated_history:
            last_msg = updated_history[-1]
            msg_key = f"{thread_id}_{last_msg.id or (len(updated_history) - 1)}"
            try:
                audio_bytes = _synthesize_speech(reply)
                if audio_bytes:
                    st.session_state.tts_cache[msg_key] = audio_bytes
                    st.session_state.autoplay_key = msg_key
            except Exception as exc:
                st.warning(f"Voice reply failed: {exc}")

    st.rerun()


if __name__ == "__main__":
    main()
