# Specification — Test Script Generator (Playwright/PyTest)

## Product summary

A Python + Streamlit application that turns plain-English QA scenarios into
runnable test scripts, enhanced by a **local RAG pipeline** that retrieves
semanically relevant examples before every generation call.

The user describes what they want to test; the app retrieves the most relevant
example scripts, injects them into the prompt, then calls the selected AI model
to generate ready-to-run Playwright JS or Pytest code.

**Local model:** Ollama `qwen2.5-coder:3b` — runs entirely on your machine, no
API key required.

**Cloud models (active):** Anthropic `claude-sonnet-4-6` and OpenAI `gpt-4o`—
auto-enabled when the matching API key is present in `.env`.

**RAG:** `sentence-transformers/all-MiniLM-L6-v2` embeddings + FAISS in-memory
vector index over `./examples/*.txt`. No external vector database.

---

## Primary goals

1. Generate Playwright JS tests (Page Object Model) from a plain-English scenario.
2. Generate Pytest tests from a plain-English scenario.
3. Support multiple model providers behind a single LangChain interface, switchable via the UI.
4. Retrieve semantically relevant example scripts and inject them into every prompt (RAG).
5. Work out of the box with no API key (Ollama runs offline).
6. Keep the stack simple: one Python process, no backend server, no external database.

## Non-goals

- Fine-tuning or training models
- Browser-cloud orchestration
- Autonomous end-to-end planning agents
- Enterprise auth / multi-user features
- Full visual test authoring
- Large-scale production observability
- External vector databases (Pinecone, Weaviate, etc.)
- Side-by-side provider comparison UI

---

## Target users

- QA engineers and SDETs writing UI automation
- Developers exploring how different models generate test code
- Learners bootstrapping a Playwright or Pytest test suite quickly

---

## Implemented capabilities (Phase 1)

### UI — `app.py`

Wide two-column Streamlit layout.

**Left column — inputs:**

| Field | Widget | Notes |
|---|---|---|
| Model | `st.radio` | Ollama active; Claude and GPT-4o shown with Phase 2 caption |
| App URL | `st.text_input` | Optional context for the prompt |
| App Name | `st.text_input` | Optional context |
| Key Features | `st.text_area` | Optional context |
| User Roles | `st.text_input` | Optional context |
| Test Scenario | `st.text_area` | Required; plain-English description |
| Script Type | `st.radio` | "Playwright JS" → `playwright-js`; "Pytest" → `pytest-only` |
| Generate button | `st.button` | Primary, full-width |

**Right column — output:**

- `st.code` block with language hint (`javascript` or `python`)
- `st.caption` showing model name and generation time in ms
- `st.download_button` with timestamped filename
- `st.error` on failure or missing scenario

### Generation

- System prompt enforces Page Object Model conventions and role-based selectors.
- `route_model()` retrieves top-3 semantically relevant examples via `rag.retriever.retrieve_examples()` before calling the LLM.
- User prompt injects retrieved examples as a `RELEVANT EXAMPLES` few-shot block, then app context (URL, name, features, roles), then the scenario.
- Framework-specific instructions appended per `script_type`.
- All three providers share the same prompt structure via `build_user_prompt(..., examples=[...])`.
- Output is extracted from markdown code fences if the model wraps it in them (`utils.output_helpers.extract_code`).

### RAG pipeline — `rag/retriever.py`

| Step | Detail |
|---|---|
| Document loading | Reads `./examples/*.txt` filtered by script-type prefix (`playwright_ts` or `pytest`) |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2` (CPU, ~90 MB, downloaded once) |
| Vector index | FAISS in-memory, built per prefix on first call, cached via `lru_cache` |
| Retrieval | `similarity_search(query, k=3)` returns top-3 documents by cosine similarity |
| Graceful degradation | Returns `[]` on any error; generation proceeds without examples |

### Script types

| Key | Description | Output file extension |
|---|---|---|
| `playwright-js` | Playwright JS/TS with `@playwright/test`, async/await, POM | `.spec.js` |
| `pytest-only` | Pytest with `playwright.sync_api`, sync API, POM, fixtures | `.py` |

### Output file naming

`test_generated_YYYYMMDD_HHMMSS.spec.js` or `test_generated_YYYYMMDD_HHMMSS.py`

---

## Architecture

### No HTTP server

There is no Express/Flask server. The UI calls `route_model()` directly as an
in-process Python function. All I/O is within a single `streamlit run app.py`
process.

### Internal API contract

**`route_model(provider, payload)`** — `services/model_router.py`

```python
# Input
provider: str  # "local" | "claude" | "openai"
payload: {
    "app_description": {
        "app_url": str,       # optional
        "app_name": str,      # optional
        "key_features": str,  # optional
        "user_roles": str,    # optional
    },
    "scenario": str,          # required
    "script_type": str,       # "playwright-js" | "pytest-only"
    # Note: "examples" key is injected by route_model() via RAG — not supplied by caller
}

# Success response
{"script": str, "model": str, "duration_ms": int}

# Failure response
{"error": str}
```

### Module layout

```
├── app.py                    ← Streamlit UI (entry point)
├── services/
│   ├── model_router.py       ← RAG retrieval + provider dispatch
│   ├── local_model.py        ← LangChain ChatOllama
│   ├── claude_model.py       ← LangChain ChatAnthropic
│   └── openai_model.py       ← LangChain ChatOpenAI
├── rag/
│   └── retriever.py          ← FAISS index + semantic search
├── prompts/
│   └── test_prompts.py       ← build_system_prompt(), build_user_prompt(examples=)
├── utils/
│   └── output_helpers.py     ← get_filename(), get_language(), extract_code()
├── examples/
│   └── *.txt                 ← RAG corpus
├── requirements.txt
├── .env.example
└── README.md
```

### Provider model details

| Provider | Model | LangChain class | Auth |
|---|---|---|---|
| `local` | `qwen2.5-coder:3b` | `ChatOllama` | None (Ollama local server) |
| `claude` | `claude-sonnet-4-6` | `ChatAnthropic` | `ANTHROPIC_API_KEY` |
| `openai` | `gpt-4o` | `ChatOpenAI` | `OPENAI_API_KEY` |

---

## Dependencies

```
# Core
streamlit>=1.35.0
python-dotenv>=1.0.0

# LangChain provider abstraction
langchain>=0.2.0
langchain-core>=0.2.0
langchain-community>=0.2.0
langchain-huggingface>=0.0.3
langchain-ollama>=0.1.0
langchain-anthropic>=0.1.0
langchain-openai>=0.1.0

# RAG — local semantic retrieval
sentence-transformers>=2.7.0
faiss-cpu>=1.8.0

# Cloud SDK pass-throughs (used by LangChain wrappers)
anthropic>=0.28.0
openai>=1.30.0
```

> **Ollama** must be installed and running separately — see [ollama.com](https://ollama.com).

---

## Environment variables

| Variable | Required for | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude | Anthropic Claude API key. If absent, UI falls back to local model. |
| `OPENAI_API_KEY` | GPT-4o | OpenAI API key. If absent, UI falls back to local model. |

> Ollama (local model) requires no environment variables.

---

## Success criteria

1. `streamlit run app.py` starts with no errors.
2. Ollama is running and `ollama list` shows `qwen2.5-coder:3b`.
3. Submitting a scenario returns real model output in the UI.
4. The RAG expander shows retrieved examples with their source filenames.
5. Stopping Ollama and generating shows a clean error message (not a crash).
6. Both script types produce a downloadable file with the correct extension.
7. Model name and generation time are shown in the output caption.
8. Setting `ANTHROPIC_API_KEY` enables the Claude provider end-to-end.
9. Setting `OPENAI_API_KEY` enables the GPT-4o provider end-to-end.
10. If a cloud API key is absent, the UI shows a warning and falls back to local.
