import os
import time

import streamlit as st
from dotenv import load_dotenv

from services.model_router import route_model, fix_script
from services.script_runner import run_script
from utils.output_helpers import get_filename, get_language, is_cloud_env

load_dotenv()

_cloud = is_cloud_env()

st.set_page_config(
    page_title="Automation Test Script Generator",
    page_icon="🎭",
    layout="wide",
)

st.title("🧪 Automation Test Script Generator")
st.caption("""
Generate **Playwright JS** and **Pytest** scripts from plain-English test scenarios.

Describe what you want to test — the app retrieves relevant examples, builds a 
structured prompt, and returns production-ready code.

**Models**
- 🤖 Ollama — runs locally, no API key
- ☁️ Claude — using Claude Sonnet 4.6, activate with API key

**RAG Mode**
- FAISS + Ollama embeddings (local)
- Voyage AI `voyage-3-lite` (cloud)

---
*UI: Streamlit*
""")
st.info("🔍 **RAG enabled** — relevant example scripts are retrieved and injected into every prompt.", icon=None)

# ── Sidebar: BYOK API keys + RAG mode ───────────────────────────────────────
with st.sidebar:
    st.header("🔑 API Keys")
    st.caption("Required for Claude cloud model. Passed directly at call time — never stored or logged.")
    sidebar_anthropic_key = st.text_input(
        "Anthropic API Key",
        type="password",
        placeholder="sk-ant-...",
        help="Your Anthropic key from console.anthropic.com — required for the Claude model.",
    )

    st.caption("""This app uses 1 local model (Ollama) and 1 cloud model (Claude). 
               
               The local model runs without an API key but requires Ollama 
               to be installed and running on your machine. It is not setup
               to work in a hosted environment.

               The cloud model requires an Anthropic API key but can be 
               used in any environment.""")
    
    st.divider()
    st.header("🔍 RAG Mode")
    if _cloud:
        st.info("Local FAISS requires Ollama. Not available in hosted environment.")
        _rag_options = ["Voyage AI (Cloud)"]
    else:
        _rag_options = ["FAISS (Local)", "Voyage AI (Cloud)"]
    rag_mode = st.radio(
        "RAG Mode",
        options=_rag_options,
        help="FAISS requires Ollama running locally. Voyage AI works in all environments.",
    )

# ── VOYAGE_API_KEY guard ──────────────────────────────────────────────────────
_voyage_api_key: str | None = None
if rag_mode == "Voyage AI (Cloud)":
    try:
        _voyage_api_key = st.secrets.get("VOYAGE_API_KEY")
    except Exception:
        _voyage_api_key = None
    _voyage_api_key = _voyage_api_key or os.getenv("VOYAGE_API_KEY")
    if not _voyage_api_key:
        st.error(
            "**VOYAGE_API_KEY is not set.** "
            "Add it to your Streamlit secrets (`secrets.toml`) or as a `VOYAGE_API_KEY` "
            "environment variable to use Voyage AI RAG mode."
        )
        st.stop()

left, right = st.columns([1, 1])

# ── Left column: inputs ──────────────────────────────────────────────────────
with left:
    st.subheader("Configuration")

    _model_options = (
        ["☁️ Claude"]
        if _cloud
        else ["🤖 Ollama (qwen2.5-coder:3b)", "☁️ Claude"]
    )

    model_choice = st.radio(
        "Model",
        options=_model_options,
        index=0,
    )

    if _cloud:
        st.info(
            "🖥️ The local Ollama model is not available in this hosted environment. "
            "To use Ollama, clone the repo and run locally: [YOUR_GITHUB_URL](YOUR_GITHUB_URL)",
            icon=None,
        )

    if model_choice == "☁️ Claude":
        if sidebar_anthropic_key:
            provider = "claude"
            st.caption("Model: `claude-sonnet-4-6`")
        else:
            st.caption("⚠️ No Anthropic API key provided — enter it in the sidebar.")
            provider = "local"
    else:
        provider = "local"

    st.divider()

    app_url = st.text_input("App URL", value="https://www.saucedemo.com/")
    app_name = st.text_input("App Name", value="Sauce Demo")
    key_features = st.text_area(
        "Key Features",
        value="Login, product catalog, shopping cart, checkout, order confirmation",
        height=80,
    )
    user_roles = st.text_input("User Roles", value="standard_user, locked_out_user, problem_user, performance_glitch_user")

# Internal key mapping
_SCRIPT_TYPE_MAP = {
    "Playwright JS": "playwright-js",
    "Pytest": "pytest-only",
}

# ── Right column: scenario, generate, output ─────────────────────────────────
with right:
    st.subheader("Test Scenario")

    scenario = st.text_area(
        "Test Scenario",
        value="Log in using username standard_user and password secret_sauce, then verify the products page loads.",
        height=150,
        label_visibility="collapsed",
    )

    script_type_label = st.radio(
        "Script Type",
        options=["Playwright JS", "Pytest"],
        index=0,
        horizontal=True,
    )

    generate = st.button("⚡ Generate Test Script", type="primary", use_container_width=True)

    st.divider()
    st.subheader("Generated Script")

    if generate:
        if not scenario or not scenario.strip():
            st.error("Please enter a test scenario before generating.")
        else:
            script_type_key = _SCRIPT_TYPE_MAP[script_type_label]
            app_description = {
                "app_url": app_url,
                "app_name": app_name,
                "key_features": key_features,
                "user_roles": user_roles,
            }

            with st.status("Generating test script…", expanded=True) as status:
                start_ms = int(time.time() * 1000)
                status.write("🔍 Retrieving relevant examples…")
                from rag.retriever import retrieve_examples_with_mode
                retrieved = retrieve_examples_with_mode(
                    query=scenario.strip(),
                    script_type=script_type_key,
                    k=3,
                    rag_mode=rag_mode,
                    voyage_api_key=_voyage_api_key,
                )
                status.write("🤖 Calling model — this may take a moment…")
                _effective_api_key = (
                    sidebar_anthropic_key if provider == "claude"
                    else None
                )
                result = route_model(
                    provider=provider,
                    payload={
                        "app_description": app_description,
                        "scenario": scenario.strip(),
                        "script_type": script_type_key,
                        "api_key": _effective_api_key,
                        "rag_mode": rag_mode,
                        "voyage_api_key": _voyage_api_key,
                    },
                )
                duration_ms = int(time.time() * 1000) - start_ms
                if "error" not in result:
                    status.update(label="✅ Script generated!", state="complete", expanded=False)
                else:
                    status.update(label="❌ Generation failed", state="error", expanded=False)

            if "error" in result:
                st.error(result["error"])
            else:
                if retrieved:
                    with st.expander(f"🔍 RAG: {len(retrieved)} example(s) retrieved", expanded=False):
                        for i, ex in enumerate(retrieved, start=1):
                            st.caption(f"Example {i}")
                            st.code(ex, language="javascript")
                lang = get_language(script_type_key)
                st.code(result["script"], language=lang)
                st.caption(
                    f"Model: `{result.get('model', 'unknown')}` · {duration_ms} ms"
                )
                filename = get_filename(script_type_key)
                st.download_button(
                    label="⬇️ Download Script",
                    data=result["script"],
                    file_name=filename,
                    mime="text/plain",
                )
                # Persist for the Run button
                st.session_state["last_script"] = result["script"]
                st.session_state["last_script_type"] = script_type_key
                st.session_state["messages_history"] = result.get("messages_history", [])
                st.session_state["run_results"] = None  # reset previous run
    elif st.session_state.get("last_script"):
        lang = get_language(st.session_state["last_script_type"])
        st.code(st.session_state["last_script"], language=lang)
        filename = get_filename(st.session_state["last_script_type"])
        st.download_button(
            label="⬇️ Download Script",
            data=st.session_state["last_script"],
            file_name=filename,
            mime="text/plain",
        )
    else:
        st.info("Fill in the scenario above and click **⚡ Generate Test Script**.")

    # ── Run button (only when a script has been generated) ───────────────────
    if st.session_state.get("last_script"):
        st.divider()
        run_clicked = st.button("▶ Run Script", type="secondary", use_container_width=True)
        if run_clicked:
            with st.spinner("Running tests in headed browser…"):
                run_result = run_script(
                    st.session_state["last_script"],
                    st.session_state["last_script_type"],
                )
            st.session_state["run_results"] = run_result
            st.rerun()

# ── Test Results (full-width, below both columns) ────────────────────────────
run_data = st.session_state.get("run_results")
if run_data is not None:
    with st.expander("Test Results", expanded=True):
        st.warning(
            "⚠️ This output is from executing AI-generated code. "
            "Always review the script above before running it."
        )

        if "error" in run_data:
            st.error(run_data["error"])
            if run_data.get("remediation"):
                st.markdown("**Run these commands to fix the issue:**")
                st.code("\n".join(run_data["remediation"]), language="bash")
        else:
            passed = run_data.get("passed", False)
            duration_s = run_data.get("duration_ms", 0) / 1000
            if passed:
                st.success(f"✅ PASSED — completed in {duration_s:.1f}s")
            else:
                st.error(f"❌ FAILED — completed in {duration_s:.1f}s")

            st.code(run_data.get("stdout", "(no output)"), language="text")

# ── Fix Error (full-width, shown after a failed run) ─────────────────────────
_run_failed = (
    run_data is not None
    and not run_data.get("passed", False)
    and st.session_state.get("messages_history")
    and st.session_state.get("last_script")
)
if _run_failed:
    st.divider()
    with st.container(border=True):
        st.subheader("🔧 Fix Error")
        st.caption(
            "Paste the error or stack trace below. "
            "The model will continue from the same conversation and return a corrected script."
        )
        error_input = st.text_area(
            "Error Message / Stack Trace",
            height=160,
            placeholder="Paste the full error message or stack trace here…",
            key="fix_error_input",
        )
        fix_clicked = st.button("🔧 Fix Script", type="primary")

        if fix_clicked:
            if not error_input or not error_input.strip():
                st.error("Please paste an error message before submitting.")
            else:
                _fix_api_key = (
                    sidebar_anthropic_key if provider == "claude"
                    else None
                )
                with st.spinner("Sending error to model and regenerating…"):
                    fix_result = fix_script(
                        provider=provider,
                        payload={"api_key": _fix_api_key},
                        messages_history=st.session_state["messages_history"],
                        error_text=error_input.strip(),
                    )
                if "error" in fix_result:
                    st.error(fix_result["error"])
                else:
                    st.session_state["last_script"] = fix_result["script"]
                    st.session_state["messages_history"] = fix_result.get(
                        "messages_history", st.session_state["messages_history"]
                    )
                    st.session_state["run_results"] = None
                    st.rerun()
