"""
Lightweight RAG retriever supporting two retrieval modes:

- FAISS (Local): LangChain + FAISS + Ollama embeddings (nomic-embed-text).
  Runs entirely on the local machine; no API key required.
- Voyage AI (Cloud): LangChain + FAISS + VoyageAI embeddings (voyage-3-lite).
  Works in hosted and cloud environments; requires VOYAGE_API_KEY.

Both modes build an in-memory FAISS index over ./examples/*.txt and return
the top-k most semantically relevant scripts for a given query.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path

import streamlit as st
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

EXAMPLES_DIR = Path(__file__).parent.parent / "examples"
EMBEDDING_MODEL = "nomic-embed-text"
OLLAMA_BASE_URL = "http://localhost:11434"

# Maps internal script_type keys to example filename prefixes
_PREFIX_MAP: dict[str, str] = {
    "playwright-js": "playwright_ts",
    "playwright-python": "pytest",
    "pytest-only": "pytest",
}

INDEX_PATH = str(Path(__file__).parent / "faiss_voyage_index")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _load_documents(prefix: str) -> list[Document]:
    """Load all .txt example files whose name starts with *prefix*."""
    docs: list[Document] = []
    for path in sorted(EXAMPLES_DIR.glob(f"{prefix}*.txt")):
        try:
            text = path.read_text(encoding="utf-8")
            docs.append(Document(page_content=text, metadata={"source": path.name}))
        except OSError as exc:
            logger.warning("Could not read example file %s: %s", path, exc)
    return docs


@lru_cache(maxsize=4)
def _build_index(prefix: str) -> FAISS | None:
    """Build (and cache) a FAISS vector index for the given file prefix.

    Returns None if no matching documents are found so callers can degrade
    gracefully rather than raising.
    """
    docs = _load_documents(prefix)
    if not docs:
        logger.warning("No example files found for prefix '%s' in %s", prefix, EXAMPLES_DIR)
        return None

    embeddings = OllamaEmbeddings(
        model=EMBEDDING_MODEL,
        base_url=OLLAMA_BASE_URL,
    )
    logger.info("Building FAISS index for prefix '%s' (%d docs)", prefix, len(docs))
    return FAISS.from_documents(docs, embeddings)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def retrieve_examples(
    query: str,
    script_type: str = "playwright-js",
    k: int = 3,
) -> list[str]:
    """Return the top-*k* most semantically relevant example scripts.

    Args:
        query:       The user's test scenario (plain English).
        script_type: One of "playwright-js", "playwright-python", "pytest-only".
        k:           Maximum number of examples to retrieve.

    Returns:
        List of raw example file contents, most relevant first.
        Returns an empty list if retrieval fails — callers should handle gracefully.
    """
    prefix = _PREFIX_MAP.get(script_type, "playwright_ts")
    try:
        index = _build_index(prefix)
        if index is None:
            return []
        results = index.similarity_search(query, k=k)
        return [doc.page_content for doc in results]
    except Exception as exc:  # noqa: BLE001
        logger.error("RAG retrieval failed: %s", exc)
        return []


# ---------------------------------------------------------------------------
# Voyage AI retrieval (Cloud mode)
# ---------------------------------------------------------------------------


def load_voyage_vectorstore() -> FAISS:
    """Load the pre-built Voyage AI FAISS index from disk.

    The index must be built locally with ``python rag/build_index.py`` and
    committed to the repository before deploying to a hosted environment.
    Raises a Streamlit error and stops execution if the index is missing.
    """
    from langchain_voyageai import VoyageAIEmbeddings  # lazy import

    voyage_key = st.secrets["VOYAGE_API_KEY"]
    embeddings = VoyageAIEmbeddings(
        model="voyage-3-lite",
        voyage_api_key=voyage_key,
    )
    if not os.path.exists(INDEX_PATH):
        st.error(
            "Voyage AI FAISS index not found. "
            "Run `python rag/build_index.py` locally and commit the index."
        )
        st.stop()
    return FAISS.load_local(
        INDEX_PATH,
        embeddings,
        allow_dangerous_deserialization=True,
    )


@retry(
    wait=wait_exponential(multiplier=1, min=20, max=60),
    stop=stop_after_attempt(3),
)
def retrieve_documents(vectorstore: FAISS, query: str, k: int = 3) -> list[Document]:
    """Perform similarity search with exponential-backoff retry on transient errors."""
    return vectorstore.similarity_search(query, k=k)


def retrieve_examples_with_mode(
    query: str,
    script_type: str = "playwright-js",
    k: int = 3,
    rag_mode: str = "FAISS (Local)",
    voyage_api_key: str | None = None,
) -> list[str]:
    """Return the top-*k* most relevant example scripts using the selected RAG mode.

    Args:
        query:          The user's test scenario (plain English).
        script_type:    One of "playwright-js", "playwright-python", "pytest-only".
        k:              Maximum number of examples to retrieve.
        rag_mode:       "FAISS (Local)" or "Voyage AI (Cloud)".
        voyage_api_key: Unused in Cloud mode (key is read from st.secrets).

    Returns:
        List of raw example file contents, most relevant first.
        Returns an empty list if retrieval fails — callers should handle gracefully.
    """
    if rag_mode == "Voyage AI (Cloud)":
        try:
            vectorstore = load_voyage_vectorstore()
            results = retrieve_documents(vectorstore, query, k=k)
            return [doc.page_content for doc in results]
        except Exception as exc:  # noqa: BLE001
            logger.error("Voyage AI RAG retrieval failed: %s", exc)
            return []

    # Default: FAISS (Local) path — unchanged
    return retrieve_examples(query=query, script_type=script_type, k=k)
