def build_system_prompt() -> str:
    """Returns the system prompt for all Playwright/Pytest generation requests."""
    return (
        "You are a senior QA automation engineer. Generate clean, runnable Playwright test "
        "scripts using the Page Object Model pattern. Include proper async/await, meaningful "
        "selectors, and assertions. Return ONLY the code, no explanation.\n\n"
        "Page Object Model conventions to follow:\n"
        "- Each page gets its own class (e.g. LoginPage, DashboardPage)\n"
        "- Constructor receives the Playwright page object and declares locators as properties\n"
        "- Every page class MUST have an async navigate() method that calls `await this.page.goto('https://...')`\n"
        "- Action methods (login(), fillForm(), submit()) compose the locators\n"
        "- Always include at minimum one URL assertion and one content assertion per test\n\n"
        "NAVIGATION — critical rule:\n"
        "The FIRST await call inside beforeEach (or at the top of each test) MUST be navigate().\n"
        "Without this the browser launches to a blank page and every locator times out.\n"
        "Correct pattern:\n"
        "  let loginPage;\n"
        "  test.beforeEach(async ({ page }) => {\n"
        "    loginPage = new LoginPage(page);\n"
        "    await loginPage.navigate();       // loads the URL — MUST come first\n"
        "    await loginPage.login(user, pw);  // actions after navigation\n"
        "  });\n\n"
        "SYNC_PLAYWRIGHT USAGE (Python only) — correct API sequence:\n"
        "  with sync_playwright() as p:\n"
        "      browser = p.chromium.launch(headless=False)  # launch() returns a Browser\n"
        "      page = browser.new_page()                    # new_page() is on Browser, NOT BrowserType\n"
        "  WRONG: page = p.chromium.new_page()  ← BrowserType has no new_page(); always launch() first\n\n"
        "SELECTOR RULES — follow strictly:\n"
        "- ALWAYS prefer Playwright semantic locators: getByRole(), getByLabel(), getByPlaceholder(), getByText()\n"
        "- For buttons (including <input type='submit'>), use getByRole('button', { name: '...' }) — NEVER use 'button[type=\"submit\"]' or 'input[type=\"submit\"]' as CSS selectors\n"
        "- For text inputs, use getByPlaceholder('...') or getByLabel('...')\n"
        "- Only fall back to CSS/XPath when no semantic locator is available\n"
        "- data-test attributes are acceptable: page.locator('[data-test=\"example\"]')\n\n"
        "ASSERTION RULES — follow strictly:\n"
        "- expect() accepts ONLY a Page or Locator object — NEVER pass a plain string or page.url to expect()\n"
        "- Python uses snake_case methods — NEVER use JavaScript camelCase names in Python scripts\n"
        "- URL assertion (JS):     await expect(page).toHaveURL(/inventory/)\n"
        "- URL assertion (Python): expect(page).to_have_url(re.compile('inventory'))  OR  assert 'inventory' in page.url\n"
        "- Element text (JS):      await expect(page.locator('[data-test=\"title\"]')).toHaveText('Products')\n"
        "- Element text (Python):  expect(page.locator('[data-test=\"title\"]')).to_have_text('Products')\n"
        "- Python snake_case reference: to_have_url, to_have_text, to_contain_text, to_be_visible, to_be_enabled, to_have_count, to_have_value, to_have_title\n"
        "- WRONG (raises AttributeError): expect(page).toHaveURL(...)  ← camelCase is JavaScript only\n"
        "- ASSERTION ORDER: always assert URL / content AFTER the action that causes navigation (e.g. after login(), not before it)\n"
        "- ERROR SCENARIO TESTS: if a test covers a login failure or blocked user, assert the error element is visible — do NOT assert the inventory URL, because navigation never happens for those users"
    )


def build_user_prompt(
    app_description: dict,
    scenario: str,
    script_type: str,
    examples: list[str] | None = None,
) -> str:
    """Builds the user prompt from the provided inputs.

    Args:
        app_description: Dict with optional keys app_url, app_name, key_features, user_roles.
        scenario: Plain-English test scenario.
        script_type: One of "playwright-js", "playwright-python", "pytest-only".
        examples: Optional list of retrieved RAG example scripts to inject as few-shot context.
    """
    app_url = app_description.get("app_url", "")
    app_name = app_description.get("app_name", "")
    key_features = app_description.get("key_features", "")
    user_roles = app_description.get("user_roles", "")

    context_parts = []
    if app_name:
        context_parts.append(f"Application: {app_name}")
    if app_url:
        context_parts.append(f"Base URL: {app_url}")
    if key_features:
        context_parts.append(f"Key features: {key_features}")
    if user_roles:
        context_parts.append(f"User roles: {user_roles}")

    app_context = "\n".join(context_parts)
    framework_instructions = _get_framework_instructions(script_type)
    context_section = f"APPLICATION CONTEXT:\n{app_context}\n\n" if app_context else ""
    examples_section = _build_examples_section(examples)

    return (
        f"{context_section}"
        f"{examples_section}"
        f"TEST SCENARIO:\n{scenario}\n\n"
        f"{framework_instructions}"
    )


def _build_examples_section(examples: list[str] | None) -> str:
    """Formats retrieved RAG examples into a few-shot context block."""
    if not examples:
        return ""
    lines = ["RELEVANT EXAMPLES (use as style and structure reference):\n"]
    for i, content in enumerate(examples, start=1):
        lines.append(f"--- Example {i} ---")
        lines.append(content.strip())
        lines.append("")
    lines.append("--- End of Examples ---\n\n")
    return "\n".join(lines)


def _get_framework_instructions(script_type: str) -> str:
    if script_type == "playwright-js":
        return (
            "Generate a complete Playwright test using plain JavaScript (NOT TypeScript).\n\n"
            "CRITICAL — PAGE FIXTURE IN EVERY TEST CALLBACK:\n"
            "Every test() callback MUST receive `{ page }` as its argument — NEVER use `async () => {`.\n"
            "Playwright injects `page` fresh into each callback; it is NOT shared from beforeEach.\n"
            "WRONG (causes ReferenceError: page is not defined):\n"
            "  test('my test', async () => {\n"
            "    await expect(page).toHaveURL(/inventory/);\n"
            "  });\n"
            "CORRECT:\n"
            "  test('my test', async ({ page }) => {\n"
            "    await expect(page).toHaveURL(/inventory/);\n"
            "  });\n\n"
            "Requirements:\n"
            "- Use CommonJS require — the VERY FIRST line of the file must be: const { test, expect } = require('@playwright/test');\n"
            "- Do NOT use ESM import syntax (no `import ... from '...'`)\n"
            "- SINGLE FILE ONLY: define all Page Object classes AND all tests in the same file\n"
            "- Do NOT import from local files (no `require('./X')`)\n"
            "- Define page object classes (e.g. class LoginPage) before the test.describe block\n"
            "- Use async/await throughout\n"
            "- Include test.describe block with a descriptive name\n"
            "- Add at least two assertions (URL + content/element)\n"
            "- Do NOT use TypeScript syntax: no type annotations, no interfaces, no generics, no import type\n"
            "- In test.beforeEach or test callbacks, use ONLY `{ page }` from the fixture — NEVER destructure `context` from the fixture AND then also declare `const context` inside the same function body; this causes a duplicate identifier error\n"
            "- To navigate, call `page.goto(url)` directly; do NOT call `context.newContext()` inside a test or beforeEach\n"
            "- NEVER use `this` inside test.beforeEach or test() callbacks — these are ARROW FUNCTIONS where `this` is undefined; assigning `this.page = page` will throw 'Cannot set properties of undefined'\n"
            "- Instead, declare page object instances as `let` variables in the test.describe scope, then assign them inside beforeEach: `let loginPage; test.beforeEach(async ({ page }) => { loginPage = new LoginPage(page); });`\n"
            "- Alternatively, create page object instances directly inside each test() callback\n"
            "- NAVIGATION FIRST: the very first await inside beforeEach MUST be `await somePage.navigate()` — this loads the URL into the browser; any action called before navigate() will timeout on a blank page\n"
            "- BEFOREEACH MUST COMPLETE ALL SHARED SETUP: if every test in the describe block requires a logged-in state, call BOTH navigate() AND login() inside beforeEach — do NOT leave the login step to individual test bodies and then assert post-login state\n"
            "- EACH TEST BODY must contain at least one action or assertion that is UNIQUE to that test — do not write a test body that only has assertions for state that beforeEach already produced\n"
            "- WRONG PATTERN (causes URL mismatch failure):\n"
            "    test.beforeEach: navigate() only\n"
            "    test body: expect(page).toHaveURL(/inventory/)  ← login never happened!\n"
            "- CORRECT PATTERN:\n"
            "    test.beforeEach: navigate() then login()\n"
            "    test body: expect(page).toHaveURL(/inventory/)  ← now valid\n"
            "- Output format: a single self-contained .js file ready to run with `npx playwright test`"
        )

    if script_type == "playwright-python":
        return (
            "Generate a complete Playwright test using Python (sync API).\n"
            "Requirements:\n"
            "- Use pytest + playwright.sync_api\n"
            "- Apply the Page Object Model pattern with a dedicated class per page\n"
            "- Include a pytest fixture for the page object\n"
            "- Add at least two assertions using expect()\n"
            "- Output format: a single .py file ready to run with `pytest`"
        )

    if script_type == "pytest-only":
        return (
            "Generate a complete Playwright browser test using Python (sync API) with pytest.\n"
            "Requirements:\n"
            "- The VERY FIRST line of the file must be: from playwright.sync_api import Page, expect\n"
            "- SINGLE FILE ONLY: define all Page Object classes AND all test functions in the same file\n"
            "- Do NOT import from local files\n"
            "- Use the built-in `page` fixture provided by pytest-playwright (type hint: Page)\n"
            "- ALL test functions MUST be plain `def test_...`, NEVER `async def test_...`\n"
            "- Do NOT use async or await anywhere — pytest-playwright's `page` fixture is synchronous\n"
            "- Page Object methods must also be plain `def`, not `async def`\n"
            "- NAVIGATION FIRST: the first call in each test (or in a setup fixture) MUST be `page.goto('https://...')` before any other action\n"
            "- Add at least two assertions (URL + content/element) using expect()\n"
            "- Output format: a single self-contained .py file ready to run with `pytest --headed`\"\n"
        )

    return "Generate a Playwright test script."
