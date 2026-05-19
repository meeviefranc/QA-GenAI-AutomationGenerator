# QA GenAI Automation Generator

> AI-powered test script generation for QA engineers — describe a scenario in plain English, get production-ready Playwright JS and Pytest scripts in seconds.

This is the second part of the test script generator portfolio project to demonstrate the intersection of **QA automation engineering** and **applied AI** — combining large language models, retrieval-augmented generation, and a local-first architecture designed for real-world testing workflows. In addition, user can run the script to test the generated code. The user can continue conversation with the AI to fix the error or improve the test.

In this version, this framework shows how to use :
1. Local model using Ollama `qwen2.5-coder:3b` paired with a local RAG setup FAISS + Ollama embeddings - allowing local run of this repository
2. Cloud model using Claude `claude-sonnet-4-6` paired with cloud RAG setup Voyage AI `voyage-3-lite` - where Claude API Key is available, you can use it to run this repository. This cloud setup is the only available option for hosted environment (Streamlit Community Cloud). The API Key is entered in the UI and are not logged or persisted anywhere in the application.

The app is hosted in this url: vf-app-genai-automationgenerator.streamlit.app
A demo video is available in docs/HowToGenerateScriptUsingClaudeAPI.mp4 and docs/HowToFixErrorsUntilTestPass.mp4

## Demo Video

https://github.com/user-attachments/assets/5ecf006f-373f-4b08-83f1-1654bc4d6539

https://github.com/user-attachments/assets/797444e8-165c-470d-af64-1232b75885a9

---

## What It Does

Instead of writing test scripts from scratch, you describe what you want to test in plain English. The app uses an LLM — running locally or via a cloud API — to generate a complete, structured test script grounded in real examples retrieved from a local vector index.

**Input:**
> *"Test that a user can log in with valid credentials and see the dashboard with their username displayed"*

**Output:** A complete Playwright JS test with Page Object Model structure, `async/await`, meaningful selectors, and assertions — or an equivalent Pytest script with fixtures and `conftest.py` — ready to run.

---

## Key Engineering Decisions

**Local-first architecture** — the app runs entirely offline using Ollama. No API key, no internet connection, no cloud dependency. Cloud models are opt-in.

**RAG pipeline for grounded output** — rather than relying on the LLM alone, every generation call retrieves the top-3 semantically similar example scripts from a local FAISS vector index and injects them into the prompt. This significantly improves selector accuracy and structural consistency.

**Multi-provider model routing** — a single `route_model()` interface abstracts over Ollama, Claude, and GPT-4o. Switching providers is a UI toggle, not a code change.

**Fix Error loop** — generated scripts can be executed directly from the UI. If a run fails, paste the error trace and the app continues the existing LLM conversation thread to produce a corrected script. The full message history is preserved across every fix iteration.

**LangChain abstraction** — all LLM calls go through LangChain's chat model interface, making provider swaps and future model upgrades straightforward.

---

## Features

| Feature | Status |
|---|---|
| Natural-language scenario input | ✅ |
| Playwright JS generation (Page Object Model) | ✅ |
| Pytest generation (Page Object Model) | ✅ |
| Syntax-highlighted code viewer | ✅ |
| Download generated script as `.spec.js` / `.py` | ✅ |
| Ollama `qwen2.5-coder:3b` — fully offline, no API key | ✅ |
| Claude `claude-sonnet-4-6` — activate with `ANTHROPIC_API_KEY` | ✅ |
| RAG mode: FAISS + Ollama embeddings (local, no API key) | ✅ |
| RAG mode: Voyage AI `voyage-3-lite` (cloud) | ✅ |
| RAG mode toggle in sidebar | ✅ |
| Retrieved examples shown as collapsible UI section | ✅ |
| Run generated script in headed browser | ✅ |
| Fix Error loop — iterative error correction with full conversation history | ✅ |

---

## Tech Stack

| Layer | Technology |
|---|---|
| UI | Python 3.11+, Streamlit |
| LLM abstraction | LangChain (`langchain-core`, `langchain-community`) |
| Local model | Ollama `qwen2.5-coder:3b` via `langchain-ollama` |
| Cloud models | `langchain-anthropic` (Claude) |
| RAG embeddings (local) | Ollama `nomic-embed-text` via `langchain-ollama` |
| RAG embeddings (cloud) | Voyage AI `voyage-3-lite` via `langchain-voyageai` |
| Vector index | FAISS (CPU, in-memory) via `faiss-cpu` |

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                  Streamlit UI (app.py)               │
│  App context · Scenario input · Model selector       │
│  Output viewer · Run script · Fix Error loop         │
└───────────────────┬─────────────────────────────────┘
                    │ route_model() / fix_script()
┌───────────────────▼─────────────────────────────────┐
│              model_router.py                         │
│  1. RAG retrieval (FAISS semantic search)            │
│  2. Prompt assembly (system + user + examples)       │
│  3. Provider dispatch → local / claude              │
└───────┬─────────────────────┬───────────────────────┘
        │                     │
┌───────▼──────┐   ┌──────────▼──────────────────────┐
│  RAG Layer   │   │         LLM Providers            │
│  retriever.py│   │  local_model.py  (Ollama)        │
│  FAISS index │   │  claude_model.py (Anthropic)     │
└──────────────┘   └─────────────────────────────────┘
```

The RAG retrieval step runs before every generation call. The query is embedded, matched against the FAISS index of `./examples/*.txt`, and the top-3 results are injected into the prompt under a `RELEVANT EXAMPLES` section — giving the LLM concrete structural patterns to follow rather than generating from scratch.

---

## Project Structure

```
├── app.py                    ← Streamlit UI — layout, state, execution flow
├── services/
│   ├── model_router.py       ← RAG retrieval + provider routing + fix_script()
│   ├── local_model.py        ← LangChain ChatOllama (qwen2.5-coder:3b)
│   ├── claude_model.py       ← LangChain ChatAnthropic (claude-sonnet-4-6)
│   └── script_runner.py      ← Dependency checks + headed-browser execution
├── rag/
│   └── retriever.py          ← FAISS vector index + semantic search
├── prompts/
│   └── test_prompts.py       ← System + user prompt builders (RAG-aware)
├── utils/
│   └── output_helpers.py     ← Filename generation, code fence stripper
├── examples/
│   └── *.txt                 ← Playwright JS and Pytest example scripts
├── requirements.txt
├── .env.example
├── .streamlit/
│   ├── secrets.toml.example
│   └── secrets.toml          ← gitignored; your real keys go here
└── README.md
```

---

## Quick Start

```bash
# 1. Clone and create virtual environment
git clone <your-repo-url>
cd QA-GenAI-AutomationGenerator
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set up Ollama (local model + embeddings)
# Download from https://ollama.com/download, then:
ollama pull qwen2.5-coder:3b
ollama pull nomic-embed-text

# 4. (Optional) Add cloud LLM keys
cp .env.example .env
# Edit .env — add ANTHROPIC_API_KEY

# 5. (Optional) Set up Voyage AI for cloud RAG mode
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# Edit secrets.toml — add VOYAGE_API_KEY (free at https://dash.voyageai.com)

# 6. Run
streamlit run app.py
# Opens at http://localhost:8501
```

---

## Local Model Setup (Ollama)

The **Ollama local model** and **FAISS local RAG** are only available when running the app on your own machine. They are not available in hosted environments (e.g. Streamlit Cloud), where only Claude + Voyage AI RAG can be used.

### 1. Install Ollama

Download and install Ollama for your operating system from [ollama.com/download](https://ollama.com/download).

Verify the installation:
```bash
ollama --version
```

Ollama must be running in the background before starting the app. On macOS and Windows it starts automatically after installation. On Linux, start it manually:
```bash
ollama serve
```

### 2. Pull the required models

The app uses two Ollama models — one for code generation and one for local RAG embeddings:

```bash
# LLM — generates Playwright JS and Pytest scripts
ollama pull qwen2.5-coder:3b

# Embedding model — powers the local FAISS RAG index
ollama pull nomic-embed-text
```

Confirm both are available:
```bash
ollama list
```

You should see `qwen2.5-coder:3b` and `nomic-embed-text` in the output.

### 3. Verify Ollama is running

The app communicates with Ollama over its local HTTP API at `http://localhost:11434`. You can verify it is running:
```bash
curl http://localhost:11434
# Expected: "Ollama is running"
```

### 4. Local RAG mode

When Ollama is running, select **FAISS (Local)** in the RAG Mode sidebar toggle. The app will use `nomic-embed-text` to embed your query and retrieve the most relevant example scripts from `./examples/` — no API key or internet connection required.

If Ollama is not running, switch RAG Mode to **Voyage AI (Cloud)** and provide a `VOYAGE_API_KEY`.

---

## Running Generated Scripts

**Playwright JS prerequisites:**
```bash
npm install
npx playwright install chromium
```

**Pytest prerequisites:**
```bash
pip install pytest playwright pytest-playwright
playwright install chromium
```

Once prerequisites are met, click **▶ Run Script** in the UI. Results expand automatically with pass/fail status, duration, and full stdout. Failed runs surface the **🔧 Fix Error** panel — paste the stack trace and the app sends the full conversation history back to the model for a corrected script.

---

## Environment Variables

### `.env` — cloud LLM keys

| Variable | Required for | Get it at |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude | console.anthropic.com |

### `.streamlit/secrets.toml` — Voyage AI RAG

```toml
VOYAGE_API_KEY = "your-key-here"
```

Free key at [dash.voyageai.com](https://dash.voyageai.com). Required only for Voyage AI (Cloud) RAG mode; FAISS (Local) mode uses Ollama and needs no key.

> When deploying to Streamlit Cloud, add keys under **Settings → Secrets** instead of using either file.

---

## Demo Application

The app is configured to target **[SauceDemo](https://www.saucedemo.com/)** — a purpose-built e-commerce test site — making it easy to run and verify generated scripts end-to-end without needing access to a private system.

---

## About This Project

This project was built to demonstrate applied AI engineering skills in a QA automation context — specifically:

- Integrating LLMs into a developer tooling workflow
- Implementing a RAG pipeline with local and cloud embedding providers
- Designing a local-first architecture that degrades gracefully to cloud
- Building iterative AI workflows (the Fix Error loop as a multi-turn conversation)
- Abstracting over multiple LLM providers behind a clean routing interface

It reflects a deliberate move toward **AI-augmented QA engineering** — using LLMs not as a replacement for automation expertise, but as a force multiplier for engineers who already understand what good test code looks like.
