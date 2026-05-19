# Project Memory

## What this project is

Build a GitHub portfolio project that shows:

"I can use AI to generate accurate QA automation scripts from plain-English scenarios using RAG-enhanced prompting."

Not a startup. Not a full platform.
A clean end-to-end AI QA demo with local retrieval, multiple providers, and a transparent UI.

## What "AI cloud models" means here

This project supports multiple provider families via a common LangChain interface:

- **Ollama** (qwen2.5-coder:3b) — local, no API key, always available
- **Anthropic** (claude-sonnet-4-6) — active when ANTHROPIC_API_KEY is set
- **OpenAI** (gpt-4o) — active when OPENAI_API_KEY is set

All three providers are implemented and switchable from the UI radio selector.
If a cloud key is absent, the UI falls back to the local Ollama model with a warning caption.

## RAG pipeline decisions

- **Embedding model:** sentence-transformers/all-MiniLM-L6-v2 — CPU-only, ~90 MB, downloaded once
  and cached by HuggingFace. Chosen over OpenAI embeddings to avoid API cost and external dependency for retrieval.
- **Vector store:** FAISS in-memory via aiss-cpu. Index is built per script-type prefix
  (playwright_ts / pytest) on first call and held in lru_cache. Nothing is written to disk.
- **Corpus:** ./examples/*.txt — 12 example scripts (6 Playwright JS + 6 Pytest) covering login,
  cart, checkout, logout, products, and multi-user scenarios for SauceDemo.
- **Retrieval:** Top-3 results by cosine similarity, injected as a RELEVANT EXAMPLES few-shot
  block in the user prompt. The LLM uses them for selector style, structure, and assertion patterns.
- **Graceful degradation:** If retrieval fails for any reason, generation proceeds without examples.

## Key product bets

1. Test generation is more useful when the model is shown real working examples — RAG is the primary quality lever.
2. Provider abstraction via LangChain keeps model_router.py clean and makes adding new providers a one-function change.
3. A small example corpus (12 files) is sufficient for meaningful semantic retrieval without complexity.
4. The RAG expander in the UI makes the system transparent and portfolio-friendly — reviewers can see exactly what context was used.

## Constraints to remember

- Keep the project portable so the folder can be moved into a standalone repo.
- No external vector databases — FAISS in-memory is the ceiling.
- Prefer explicit modules and simple interfaces.
- All three providers share the same prompt structure via uild_user_prompt(examples=).
- Do not diverge provider implementations — keep the return shape {script, model, duration_ms} consistent.

## Architecture summary

`
User scenario
    └─► route_model()
            ├─► retrieve_examples()   ← FAISS semantic search over examples/*.txt
            │       └─► top-3 relevant scripts
            └─► build_user_prompt(..., examples=[...])
                    └─► LLM (Ollama / Claude / GPT-4o)
                            └─► generated script
`

## History

- Initial scaffold: Ollama local model only, no RAG, Phase 2 providers stubbed.
- RAG addition (May 2026): LangChain provider abstraction, FAISS/sentence-transformers retrieval,
  Claude and GPT-4o fully implemented, retrieved examples shown in UI expander.
