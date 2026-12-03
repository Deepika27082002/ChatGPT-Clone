# ChatGPT Clone

A personal ChatGPT-style AI assistant built with Python, Streamlit, LangGraph, and Google Gemini. It supports multi-thread conversations, document Q&A (RAG), web search, long-term memory, voice input/output, token-by-token streaming, and LangSmith tracing.

## What It Can Do

- **Multi-thread conversations**: Start new chats, switch between saved threads in the sidebar, and delete old ones. Messages and thread metadata are saved locally in SQLite (`data/chatbot_memory.db`), alongside LangGraph state checkpoints (`data/langgraph_checkpoints.sqlite`).
- **Token-by-token streaming**: Responses stream live in the chat window with a typing cursor.
- **Voice chat**: Record a voice message directly from the chat input bar (transcribed with Gemini) and listen to spoken replies generated with `gTTS` (with a toggle in the sidebar to mute or replay any message).
- **Document Q&A (RAG)**: Attach `.pdf`, `.docx`, `.txt`, `.md`, `.py`, or `.csv` files in the chat bar to index them into Chroma (`gemini-embedding-001`) scoped to the active thread.
- **Built-in agent tools**:
  - **Web Search**: Uses Tavily Search for current events and live info.
  - **Document Search**: Searches files uploaded in the current thread.
  - **Long-term Memory**: Saves and recalls important facts or preferences per thread.
  - **Calculator**: Evaluates math expressions safely.
- **Model switching**: Switch between `gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-1.5-flash`, and `gemini-1.5-pro` from the sidebar.
- **LangSmith tracing**: Automatically logs agent runs and voice transcriptions when configured in `.env`.

## Project Structure

```text
ChatGPT-Clone/
├── app.py              # Streamlit UI, streaming, voice I/O, and thread sidebar
├── agent.py            # LangGraph workflow, Gemini model setup, and SQLite checkpointer
├── tools.py            # Calculator, Tavily web search, RAG, and memory tools
├── rag.py              # File parsing (PDF/DOCX/text) and Chroma vector store
├── database.py         # SQLAlchemy models and CRUD helpers for threads, chats, and memory
├── requirements.txt    # Python dependencies
├── Dockerfile          # Container image for AWS ECR / App Runner
├── .dockerignore       # Files excluded from Docker builds
├── .env.example        # Environment variable template
├── AWS_DEPLOY.md       # Step-by-step AWS (ECR/App Runner & EC2) deploy guide
├── deploy/             # EC2 setup script, systemd unit, and Nginx config
└── .env                # API keys and LangSmith configuration (not committed)
```

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/Deepika27082002/ChatGPT-Clone.git
cd ChatGPT-Clone
```

### 2. Create a virtual environment and install dependencies

Using `venv`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Or using `conda`:

```bash
conda create -n chatgptclone python=3.11 -y
conda activate chatgptclone
pip install -r requirements.txt
```

### 3. Configure `.env`

Create a `.env` file in the project root with your keys:

```env
GOOGLE_API_KEY=your_google_api_key
TAVILY_API_KEY=your_tavily_api_key

# Optional: override the default model
GEMINI_MODEL=gemini-2.5-flash

# Optional: LangSmith tracing
LANGSMITH_TRACING=true
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_PROJECT=chatgptclone
```

## Run the App

```bash
streamlit run app.py
```

Once it starts, open the local URL shown in your terminal (usually `http://localhost:8501`).

## Deploy on AWS

See [AWS_DEPLOY.md](AWS_DEPLOY.md) for instructions on deploying with either **Docker + Amazon ECR + AWS App Runner** or **Amazon EC2 (Ubuntu + systemd + Nginx)**.
