import os
import re
from datetime import datetime


def is_cloud_env() -> bool:
    """Returns True when running on Streamlit Community Cloud.

    Streamlit Community Cloud sets the STREAMLIT_SHARING_MODE environment
    variable automatically. Local and self-hosted deployments do not set it.
    """
    return bool(os.environ.get("STREAMLIT_SHARING_MODE"))


def get_filename(script_type: str) -> str:
    """Returns a timestamped filename for the generated script."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if script_type in ("playwright-python", "pytest-only"):
        return f"test_generated_{timestamp}.py"
    return f"test_generated_{timestamp}.spec.js"


def get_language(script_type: str) -> str:
    """Returns the code block language hint for st.code."""
    if script_type in ("playwright-python", "pytest-only"):
        return "python"
    return "javascript"


def slugify(text: str) -> str:
    """Converts a string to a URL/filename-safe slug (max 50 chars)."""
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-")[:50]


def extract_code(text: str) -> str | None:
    """Strips markdown code fences if the model wraps output in them."""
    match = re.search(r"```[\w]*\n([\s\S]*?)```", text)
    return match.group(1).strip() if match else None


def fix_js_test_fixtures(script: str) -> str:
    """Ensures Playwright JS test() callbacks declare the { page } fixture.

    Small models often emit `async () => {}` instead of `async ({ page }) => {}`.
    This corrects that silently so the generated script runs without a
    ReferenceError.
    """
    # Fix: test('name', async () => {  →  test('name', async ({ page }) => {
    fixed = re.sub(
        r"(test(?:\.\w+)?\s*\((?:'[^']*'|\"[^\"]*\"|`[^`]*`)\s*,\s*async\s*)\(\s*\)\s*=>",
        r"\1({ page }) =>",
        script,
    )
    # Fix: test.beforeEach(async () => {  →  test.beforeEach(async ({ page }) => {
    fixed = re.sub(
        r"(test\.(?:beforeEach|afterEach|beforeAll|afterAll)\s*\(\s*async\s*)\(\s*\)\s*=>",
        r"\1({ page }) =>",
        fixed,
    )
    return fixed
