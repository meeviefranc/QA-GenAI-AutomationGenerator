from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from prompts.test_prompts import build_system_prompt, build_user_prompt
from utils.output_helpers import extract_code, is_cloud_env

MODEL_ID = "qwen2.5-coder:3b"
OLLAMA_BASE_URL = "http://localhost:11434"


def generate_with_local(payload: dict) -> dict:
    """Generates a Playwright/Pytest script via Ollama using LangChain ChatOllama."""
    if is_cloud_env():
        raise EnvironmentError(
            "The local Ollama model is not available in cloud environments. "
            "Clone the repo and run locally to use Ollama."
        )

    app_description = payload.get("app_description", {})
    scenario = payload.get("scenario", "")
    script_type = payload.get("script_type", "playwright-js")
    examples = payload.get("examples", [])

    system = build_system_prompt()
    user = build_user_prompt(app_description, scenario, script_type, examples=examples)

    try:
        llm = ChatOllama(model=MODEL_ID, base_url=OLLAMA_BASE_URL)
        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        raw_text = response.content
    except Exception as exc:
        error_msg = str(exc)
        if "connect" in error_msg.lower() or "connection" in error_msg.lower():
            return {"error": "Cannot connect to Ollama. Is it running? Run: ollama serve"}
        return {"error": f"Ollama error: {error_msg}"}

    script = extract_code(raw_text) or raw_text.strip()
    script = script or "# No output was generated. Try a more descriptive scenario."
    return {
        "script": script,
        "model": MODEL_ID,
        "duration_ms": 0,
        "messages_history": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
            {"role": "assistant", "content": script},
        ],
    }


def fix_with_local(messages_history: list[dict], error_text: str) -> dict:
    """Continues the conversation thread to fix a failing script."""
    if is_cloud_env():
        raise EnvironmentError(
            "The local Ollama model is not available in cloud environments. "
            "Clone the repo and run locally to use Ollama."
        )

    fix_message = (
        f"The generated script failed with the following error:\n\n{error_text}\n\nPlease fix the script."
    )

    lc_messages = []
    for msg in messages_history:
        role = msg["role"]
        content = msg["content"]
        if role == "system":
            lc_messages.append(SystemMessage(content=content))
        elif role == "user":
            lc_messages.append(HumanMessage(content=content))
        elif role == "assistant":
            lc_messages.append(AIMessage(content=content))
    lc_messages.append(HumanMessage(content=fix_message))

    try:
        llm = ChatOllama(model=MODEL_ID, base_url=OLLAMA_BASE_URL)
        response = llm.invoke(lc_messages)
        raw_text = response.content
    except Exception as exc:
        error_msg = str(exc)
        if "connect" in error_msg.lower() or "connection" in error_msg.lower():
            return {"error": "Cannot connect to Ollama. Is it running? Run: ollama serve"}
        return {"error": f"Ollama error: {error_msg}"}

    script = extract_code(raw_text) or raw_text.strip()
    script = script or "# No output was generated."
    return {
        "script": script,
        "model": MODEL_ID,
        "duration_ms": 0,
        "messages_history": messages_history + [
            {"role": "user", "content": fix_message},
            {"role": "assistant", "content": script},
        ],
    }

