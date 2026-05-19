# CLAUDE.md — Playwright & Pytest Test Generator

This file provides context and instructions for Claude Sonnet models when working
inside this repository. Place it in the root directory.

---

## Project Overview

A Python + Streamlit application that uses AI models to generate automated test
scripts for web applications. Supports two output formats:

- **Playwright JS** — Page Object Model structure, async/await, describe blocks
- **Pytest** — sync Playwright API, conftest.py fixtures, test functions

The app is designed in two phases:

- **Phase 1 (active)** — Ollama offline model (`qwen2.5-coder:3b`) running
  locally via the Ollama HTTP API (`http://localhost:11434`)
- **Phase 2 (stubbed)** — Anthropic Claude (`claude-sonnet-4-6`) and OpenAI
  (`gpt-4o`) via cloud APIs

---

## Tech Stack

| Layer      | Technology                              |
|------------|-----------------------------------------|
| Language   | Python 3.10+                            |
| UI         | Streamlit >= 1.32.0                     |
| HTTP       | requests library                        |
| AI (P1)    | Ollama, `qwen2.5-coder:3b` (local)     |
| AI (P2)    | Anthropic SDK (`claude-sonnet-4-6`)     |
| AI (P2)    | OpenAI SDK (`gpt-4o`)                   |
| Env vars   | python-dotenv                           |

---

## Repository Structure

```
├── app.py                    # Streamlit UI — all page layout and state
├── services/
│   ├── __init__.py
│   ├── model_router.py       # Routes requests to local or cloud model
│   ├── local_model.py        # Ollama HTTP client (`qwen2.5-coder:3b`)
│   ├── claude_model.py       # Phase 2 stub — Anthropic
│   └── openai_model.py       # Phase 2 stub — OpenAI
├── prompts/
│   ├── __init__.py
│   └── test_prompts.py       # System + user prompt builders
├── utils/
│   ├── __init__.py
│   └── output_helpers.py     # Filename generation, name sanitisation
├── docs/
│   ├── project_memory.md
│   └── spec.md
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── CLAUDE.md                 # This file
```

---

## Environment Variables

Defined in `.env` (copy from `.env.example`):

| Variable           | Required    | Description                              |
|--------------------|-------------|------------------------------------------|
| `ANTHROPIC_API_KEY`| Phase 2     | Anthropic console API key                |
| `OPENAI_API_KEY`   | Phase 2     | OpenAI platform API key                  |

Phase 1 (Ollama) requires no environment variables. Ollama must be installed
and running locally — see [ollama.com](https://ollama.com).

---

## Key Conventions

### Python style
- All functions use type hints
- Services return a consistent dict shape: `{ "script": str, "model": str, "duration_ms": int }`
- Errors return: `{ "error": str }`
- No global state — pass values explicitly between functions

### Prompts
- `build_system_prompt(script_type)` sets the role and output rules
- `build_user_prompt(...)` injects app-specific details
- Both live in `prompts/test_prompts.py` — do not inline prompts in `app.py`
- Prompts must instruct the model to return **only code**, no markdown fences,
  no explanation — the output goes directly into `st.code()`

### Streamlit UI
- All session state lives in `st.session_state`
- Do not use `st.experimental_rerun()` — use `st.rerun()` (Streamlit >= 1.27)
- The Generate button is the only trigger for API calls — no auto-generation
- Show `st.spinner("Generating...")` while the model call is in flight

### Output files
- Playwright JS → `test_{app_name}_{timestamp}.spec.js`
- Pytest        → `test_{app_name}_{timestamp}.py`
- Timestamp format: `YYYYMMDD_HHMMSS`
- Filename logic lives only in `utils/output_helpers.py`

---

## Phase 2 Upgrade Instructions

When ready to activate Claude or OpenAI:

1. Add the relevant API key to `.env`
2. Implement the function in `services/claude_model.py` or
   `services/openai_model.py` — replace the `NotImplementedError` stub
3. In `services/model_router.py`, add the provider case to `route()`
4. In `app.py`, remove the `st.caption("Phase 2")` badge and enable the
   radio option for that provider

For Claude, use:
```python
import anthropic

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

def generate_with_claude(prompt: str, system: str) -> dict:
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": prompt}]
    )
    return {
        "script": message.content[0].text,
        "model": "claude-sonnet-4-6",
        "duration_ms": 0
    }
```

---

## What Claude Should and Should Not Change

### Safe to modify
- Prompt text in `prompts/test_prompts.py`
- UI layout and labels in `app.py`
- Filename format in `utils/output_helpers.py`
- The mock script content in `local_model.py`

### Requires care
- The `route()` signature in `model_router.py` — `app.py` depends on it
- The return dict shape from all service functions — `app.py` reads
  `result["script"]`, `result["model"]`, `result["duration_ms"]`, `result["error"]`
- The `script_type` string values (`"Playwright JS"` / `"Pytest"`) — these
  are used as keys in prompt selection and filename logic

### Do not touch
- `.env` — never read, write, or log API key values
- `.git/` — never modify git history or config
- Phase 2 stubs — leave `NotImplementedError` in place until Phase 2 begins

---

## Common Tasks

**Add a new script type (e.g. Cypress):**
1. Add the option to the `st.radio` in `app.py`
2. Add a `build_system_prompt` branch in `test_prompts.py`
3. Add a filename extension branch in `output_helpers.py`

**Change the local model:**
1. Update `MODEL_ID` in `local_model.py` to any model available via `ollama list`
2. Ensure the model is pulled first: `ollama pull <model-name>`

**Add a compare view (Phase 2):**
1. Call both `route("local", ...)` and `route("claude", ...)` in sequence
2. Display results in `st.columns(2)` with a diff or side-by-side `st.code`

---

## Running the App

```bash
# 1. Install Ollama from https://ollama.com and pull the model
ollama pull qwen2.5-coder:3b

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Run the app
streamlit run app.py
```

App runs at `http://localhost:8501` by default.