from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from prompts.test_prompts import build_system_prompt, build_user_prompt
from utils.output_helpers import extract_code

MODEL_ID = "claude-sonnet-4-6"


def generate_with_claude(payload: dict) -> dict:
    """Generates a Playwright/Pytest script using Claude via LangChain ChatAnthropic.

    Requires ANTHROPIC_API_KEY to be set in the environment.
    """
    app_description = payload.get("app_description", {})
    scenario = payload.get("scenario", "")
    script_type = payload.get("script_type", "playwright-js")
    examples = payload.get("examples", [])

    api_key: str | None = payload.get("api_key") or None

    system = build_system_prompt()
    user = build_user_prompt(app_description, scenario, script_type, examples=examples)

    try:
        llm_kwargs: dict = {"model": MODEL_ID, "max_tokens": 4096}
        if api_key:
            llm_kwargs["anthropic_api_key"] = api_key
        llm = ChatAnthropic(**llm_kwargs)
        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        raw_text = response.content
    except Exception as exc:
        return {"error": f"Claude error: {exc}"}

    script = extract_code(str(raw_text)) or str(raw_text).strip()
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


def fix_with_claude(messages_history: list[dict], error_text: str, api_key: str | None = None) -> dict:
    """Continues the conversation thread to fix a failing script."""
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
        llm_kwargs: dict = {"model": MODEL_ID, "max_tokens": 4096}
        if api_key:
            llm_kwargs["anthropic_api_key"] = api_key
        llm = ChatAnthropic(**llm_kwargs)
        response = llm.invoke(lc_messages)
        raw_text = response.content
    except Exception as exc:
        return {"error": f"Claude error: {exc}"}

    script = extract_code(str(raw_text)) or str(raw_text).strip()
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
