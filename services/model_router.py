from rag.retriever import retrieve_examples_with_mode
from services.local_model import generate_with_local, fix_with_local
from services.claude_model import generate_with_claude, fix_with_claude
from utils.output_helpers import fix_js_test_fixtures


def route_model(provider: str, payload: dict) -> dict:
    """Routes a generation request to the appropriate model provider.

    Before routing, enriches the payload with semantically relevant example
    scripts retrieved via the local RAG index. Retrieved examples are injected
    into the prompt to improve generation accuracy.

    Args:
        provider: One of "local" or "claude".
        payload: Dict with keys app_description, scenario, script_type.

    Returns:
        Dict with "script" and "model" keys on success, or "error" on failure.
    """
    scenario = payload.get("scenario", "")
    script_type = payload.get("script_type", "playwright-js")
    rag_mode = payload.get("rag_mode", "FAISS (Local)")
    voyage_api_key = payload.get("voyage_api_key")
    examples = retrieve_examples_with_mode(
        query=scenario,
        script_type=script_type,
        k=3,
        rag_mode=rag_mode,
        voyage_api_key=voyage_api_key,
    )
    enriched = {**payload, "examples": examples}

    if provider == "local":
        try:
            result = generate_with_local(enriched)
        except EnvironmentError as exc:
            return {"error": str(exc)}
    elif provider == "claude":
        try:
            result = generate_with_claude(enriched)
        except Exception as exc:
            return {"error": str(exc)}
    else:
        return {
            "error": f'Unknown model provider: "{provider}". Use "local" or "claude".'
        }

    if "script" in result and script_type == "playwright-js":
        result["script"] = fix_js_test_fixtures(result["script"])
    return result


def fix_script(provider: str, payload: dict, messages_history: list[dict], error_text: str) -> dict:
    """Continues the LLM conversation thread to fix a failing generated script.

    Args:
        provider: One of "local" or "claude".
        payload: Dict optionally containing "api_key" for cloud providers.
        messages_history: Conversation so far as a list of role/content dicts.
        error_text: The error message or stack trace from the failed run.

    Returns:
        Dict with "script", "model", and updated "messages_history" on success,
        or "error" on failure.
    """
    api_key: str | None = payload.get("api_key") or None

    script_type = payload.get("script_type", "playwright-js")

    if provider == "local":
        try:
            result = fix_with_local(messages_history, error_text)
        except EnvironmentError as exc:
            return {"error": str(exc)}
    elif provider == "claude":
        try:
            result = fix_with_claude(messages_history, error_text, api_key)
        except Exception as exc:
            return {"error": str(exc)}
    else:
        return {
            "error": f'Unknown model provider: "{provider}". Use "local" or "claude".'
        }

    if "script" in result and script_type == "playwright-js":
        result["script"] = fix_js_test_fixtures(result["script"])
    return result
