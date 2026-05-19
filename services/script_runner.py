"""
script_runner.py — Executes generated test scripts in a headed browser.

Public API
----------
check_dependencies(script_type: str) -> dict
    Returns {"ok": True} or {"error": str, "remediation": list[str]}.

run_script(script: str, script_type: str) -> dict
    Runs the script in a temporary directory.
    Returns {"stdout": str, "returncode": int, "passed": bool, "duration_ms": int}
    or      {"error": str, "remediation": list[str]}.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# True when running on Streamlit Community Cloud (no display, headless required).
_IS_CLOUD = bool(os.environ.get("STREAMLIT_SHARING_MODE"))

# ---------------------------------------------------------------------------
# Playwright browser auto-install
# ---------------------------------------------------------------------------

_browsers_installed = False  # module-level flag; install at most once per container
_node_modules_installed = False  # module-level flag; npm install at most once


def _ensure_playwright_browsers() -> None:
    """Download Playwright's Chromium binary (and its OS dependencies) if needed.

    `--with-deps` makes Playwright run the correct `apt-get install` for the
    current Ubuntu version, so we don't have to maintain a hard-coded list of
    shared library names in packages.txt (which breaks across Ubuntu versions
    because e.g. libasound2 was renamed to libasound2t64 in Ubuntu 24.04).

    Runs at most once per container lifecycle; subsequent calls are no-ops.
    """
    global _browsers_installed
    if _browsers_installed:
        return
    try:
        subprocess.run(
            [sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"],
            capture_output=True,
            timeout=300,
        )
    except Exception:
        pass  # Best-effort — actual errors will surface when the test runs
    _browsers_installed = True


def _ensure_node_modules() -> None:
    """Run `npm install` in the project root if node_modules is absent.

    On SCC, Node.js is provided by packages.txt but npm packages are not
    pre-installed.  The project's package.json declares @playwright/test
    as a dev dependency, so a single `npm install` is all that is needed.

    Runs at most once per container lifecycle; subsequent calls are no-ops.
    """
    global _node_modules_installed
    if _node_modules_installed:
        return
    project_root = Path(__file__).parent.parent
    if not (project_root / "node_modules").exists():
        try:
            subprocess.run(
                ["npm", "install"],
                capture_output=True,
                timeout=180,
                cwd=str(project_root),
            )
        except Exception:
            pass  # Best-effort — errors will surface when the test runs
    _node_modules_installed = True


# ---------------------------------------------------------------------------
# Playwright JS config — headless on SCC, headed locally
# testDir is injected at runtime pointing at the temp dir. This avoids passing
# the spec path as a CLI argument, which Playwright treats as a regex and
# Windows backslashes cause "No tests found".
# ---------------------------------------------------------------------------
def _build_playwright_config(testdir: str) -> str:
    # Use forward slashes — Node accepts them on Windows and they are safe in JS strings.
    testdir_fwd = testdir.replace("\\", "/")
    headless = "true" if _IS_CLOUD else "false"
    return (
        "const { defineConfig, devices } = require('@playwright/test');\n"
        "module.exports = defineConfig({\n"
        f"  testDir: '{testdir_fwd}',\n"
        "  timeout: 30000,\n"
        "  expect: { timeout: 15000 },\n"
        f"  use: {{ headless: {headless}, viewport: {{ width: 1280, height: 720 }}, actionTimeout: 15000, navigationTimeout: 20000 }},\n"
        "  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],\n"
        "});\n"
    )

# ---------------------------------------------------------------------------
# Timeouts (milliseconds for duration_ms, seconds for subprocess)
# ---------------------------------------------------------------------------
_PYTEST_TIMEOUT_S = 120
_PLAYWRIGHT_TIMEOUT_S = 180


# ---------------------------------------------------------------------------
# Dependency checks
# ---------------------------------------------------------------------------

def check_dependencies(script_type: str) -> dict:
    """Check that all required runtime tools are present.

    Returns {"ok": True} on success or {"error": str, "remediation": list[str]}
    when anything is missing.
    """
    if script_type == "pytest-only":
        return _check_pytest_deps()
    if script_type == "playwright-js":
        return _check_playwright_js_deps()
    return {"ok": True}


def _check_pytest_deps() -> dict:
    missing: list[str] = []

    if not shutil.which("pytest"):
        missing.append("pytest CLI not found")

    for pkg in ("playwright", "pytest_playwright"):
        result = subprocess.run(
            [sys.executable, "-c", f"import {pkg}"],
            capture_output=True,
        )
        if result.returncode != 0:
            missing.append(f"Python package '{pkg}' not installed")

    if missing:
        return {
            "error": "Missing dependencies for Pytest execution:\n• " + "\n• ".join(missing),
            "remediation": [
                "pip install pytest pytest-playwright playwright",
                "playwright install",
            ],
        }

    # Packages are present — ensure the browser binary is downloaded.
    # On SCC this runs `playwright install chromium` the first time.
    _ensure_playwright_browsers()
    return {"ok": True}


def _check_playwright_js_deps() -> dict:
    if not shutil.which("node"):
        return {
            "error": "Node.js is not installed or not on PATH.",
            "remediation": ["Install Node.js LTS from https://nodejs.org"],
        }

    if not shutil.which("npx"):
        return {
            "error": "npx not found — reinstall Node.js LTS from https://nodejs.org.",
            "remediation": ["Install Node.js LTS from https://nodejs.org"],
        }

    # Node.js is present — ensure @playwright/test is installed via npm.
    # On SCC this runs `npm install` from package.json the first time.
    _ensure_node_modules()

    # On Windows, use shell=True so the shell resolves node's PATH.
    project_root = Path(__file__).parent.parent
    result = subprocess.run(
        ["node", "-e", "require('@playwright/test')"],
        capture_output=True,
        shell=True,
        cwd=str(project_root),
    )
    if result.returncode != 0:
        return {
            "error": "Missing dependencies for Playwright JS execution:\n• @playwright/test is not installed",
            "remediation": [
                "npm install -D @playwright/test",
                "npx playwright install",
            ],
        }

    # Ensure browser binaries are present (shared cache with Python playwright).
    _ensure_playwright_browsers()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Script pre-processing
# ---------------------------------------------------------------------------

def _ensure_playwright_js_import(script: str) -> str:
    """Ensure `test` is imported from @playwright/test (CJS require).

    Checks whether `test` is specifically destructured, not just whether the
    package is referenced at all (e.g. the model may only require `expect`).
    """
    import re
    has_test = bool(re.search(r"[{,]\s*test\s*[,}]", script))
    if not has_test:
        return "const { test, expect } = require('@playwright/test');\n\n" + script
    return script


def _strip_async_from_pytest(script: str) -> str:
    """Remove async/await from pytest scripts — pytest-playwright is sync-only.

    If the model generates `async def test_...` or `await page.goto(...)`,
    pytest raises 'async def functions are not natively supported'.
    """
    import re
    # async def test_... -> def test_...
    script = re.sub(r"\basync\s+def\s+(test_)", r"def \1", script)
    # async def inside page object classes -> def
    script = re.sub(r"\basync\s+def\s+", "def ", script)
    # await expr -> expr  (strip the await keyword)
    script = re.sub(r"\bawait\s+", "", script)
    return script


def _fix_pytest_browser_type_new_page(script: str) -> str:
    """Fix `p.chromium.new_page()` → launch() then new_page().

    BrowserType (p.chromium / p.firefox / p.webkit) has no new_page() method.
    The correct API is: browser = p.chromium.launch(); page = browser.new_page()
    The model sometimes collapses these into the invalid one-liner.
    """
    import re
    # p.chromium.new_page() / p.firefox.new_page() / p.webkit.new_page()
    # -> browser = p.<browser>.launch(headless=False)\n<indent>page = browser.new_page()
    def _replace(m: re.Match) -> str:
        indent = m.group(1)
        var = m.group(2)       # 'page' or whatever the lhs variable is
        browser = m.group(3)   # 'chromium', 'firefox', or 'webkit'
        return (
            f"{indent}browser = p.{browser}.launch(headless=False)\n"
            f"{indent}{var} = browser.new_page()"
        )
    script = re.sub(
        r"^( *)(\w+)\s*=\s*p\.(chromium|firefox|webkit)\.new_page\(\)",
        _replace,
        script,
        flags=re.MULTILINE,
    )
    return script


def _fix_pytest_url_assertions(script: str) -> str:
    """Replace expect(page.url) / expect(self.page.url) with assert-based checks.

    Playwright's expect() only accepts a Page or Locator, not a plain string.
    `expect(page.url).to_contain('x')` raises ValueError: Unsupported type: str.
    """
    import re
    # expect(page.url).to_contain('...') -> assert '...' in page.url
    script = re.sub(
        r"expect\(([^)]+\.url)\)\.to_contain\(['\"]([^'\"]+)['\"]\)",
        r"assert '\2' in \1",
        script,
    )
    # expect(page.url).to_have_url('...') -> same fallback
    script = re.sub(
        r"expect\(([^)]+\.url)\)\.to_have_url\(['\"]([^'\"]+)['\"]\)",
        r"assert '\2' in \1",
        script,
    )
    return script


def _fix_pytest_camel_case_assertions(script: str) -> str:
    """Convert JavaScript camelCase Playwright assertion methods to Python snake_case.

    The model sometimes generates `expect(page).toHaveURL(...)` (JS style)
    instead of `expect(page).to_have_url(...)` (Python style), which raises
    AttributeError: 'PageAssertions' object has no attribute 'toHaveURL'.
    """
    import re

    _CAMEL_TO_SNAKE = {
        "toHaveURL": "to_have_url",
        "toHaveTitle": "to_have_title",
        "toHaveText": "to_have_text",
        "toContainText": "to_contain_text",
        "toBeVisible": "to_be_visible",
        "toBeHidden": "to_be_hidden",
        "toBeEnabled": "to_be_enabled",
        "toBeDisabled": "to_be_disabled",
        "toBeChecked": "to_be_checked",
        "toBeEmpty": "to_be_empty",
        "toBeFocused": "to_be_focused",
        "toBeInViewport": "to_be_in_viewport",
        "toHaveCount": "to_have_count",
        "toHaveValue": "to_have_value",
        "toHaveAttribute": "to_have_attribute",
        "toHaveClass": "to_have_class",
        "toHaveCSS": "to_have_css",
        "toHaveId": "to_have_id",
        "toHaveJSProperty": "to_have_js_property",
    }

    for camel, snake in _CAMEL_TO_SNAKE.items():
        script = script.replace(f".{camel}(", f".{snake}(")
    return script


def _ensure_pytest_imports(script: str) -> str:
    """Guarantee the correct playwright.sync_api imports are present.

    Handles two patterns the model may produce:
    - pytest-playwright fixture style: needs `Page, expect`
    - sync_playwright() context manager style: needs `sync_playwright, expect`

    If either `expect` or `sync_playwright` is used but not imported, this
    strips any incomplete import line and prepends the correct one.
    """
    import re

    uses_sync_playwright = "sync_playwright()" in script
    uses_expect = "expect(" in script

    # Determine what's already imported from playwright.sync_api
    imported = set()
    m = re.search(r"from playwright\.sync_api import ([^\n]+)", script)
    if m:
        imported = {name.strip() for name in m.group(1).split(",")}

    needs = set()
    if uses_sync_playwright and "sync_playwright" not in imported:
        needs.add("sync_playwright")
    if uses_expect and "expect" not in imported:
        needs.add("expect")
    if "Page" not in imported:
        needs.add("Page")

    if needs:
        # Remove existing (incomplete) import line and rebuild it
        script = re.sub(r"from playwright\.sync_api import[^\n]*\n", "", script)
        all_imports = sorted(imported | needs)
        return f"from playwright.sync_api import {', '.join(all_imports)}\n" + script

    return script


# ---------------------------------------------------------------------------
# Syntax pre-flight check
# ---------------------------------------------------------------------------

def _check_syntax(script: str, script_type: str) -> dict:
    """Check syntax before execution. Returns {"ok": True} or {"error": str}."""
    if script_type == "playwright-js":
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".js", delete=False, encoding="utf-8"
        ) as f:
            f.write(script)
            tmp = f.name
        try:
            result = subprocess.run(
                ["node", "--check", tmp],
                capture_output=True,
                text=True,
                shell=True,
            )
            if result.returncode != 0:
                return {
                    "error": (
                        "Syntax error in generated JavaScript — please regenerate the script.\n\n"
                        + (result.stderr or result.stdout).strip()
                    ),
                    "remediation": [],
                }
        finally:
            Path(tmp).unlink(missing_ok=True)

    elif script_type == "pytest-only":
        import ast
        try:
            ast.parse(script)
        except SyntaxError as e:
            return {
                "error": (
                    f"Syntax error in generated Python — please regenerate the script.\n\n"
                    f"Line {e.lineno}: {e.msg}"
                ),
                "remediation": [],
            }

    return {"ok": True}


# ---------------------------------------------------------------------------
# Script execution
# ---------------------------------------------------------------------------

def run_script(script: str, script_type: str) -> dict:
    """Execute a generated test script and return the result."""
    dep_check = check_dependencies(script_type)
    if "error" in dep_check:
        return dep_check

    if script_type == "playwright-js":
        script = _ensure_playwright_js_import(script)

    if script_type in ("pytest-only", "playwright-python"):
        script = _strip_async_from_pytest(script)
        script = _fix_pytest_browser_type_new_page(script)
        script = _fix_pytest_camel_case_assertions(script)
        script = _fix_pytest_url_assertions(script)
        script = _ensure_pytest_imports(script)

    syntax_check = _check_syntax(script, script_type)
    if "error" in syntax_check:
        return syntax_check

    if script_type == "pytest-only":
        return _run_pytest(script)
    if script_type == "playwright-js":
        return _run_playwright_js(script)

    return {"error": f"Unknown script_type: '{script_type}'", "remediation": []}


def _run_pytest(script: str) -> dict:
    with tempfile.TemporaryDirectory() as tmpdir:
        spec_path = Path(tmpdir) / "test_generated.py"
        spec_path.write_text(script, encoding="utf-8")

        # Use headless on SCC (no display server); headed locally for visibility.
        headed_flag = [] if _IS_CLOUD else ["--headed"]
        cmd = [sys.executable, "-m", "pytest", str(spec_path), "-v", "--tb=short"] + headed_flag
        start_ms = int(time.time() * 1000)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=_PYTEST_TIMEOUT_S,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return {
                "error": f"Test execution timed out after {_PYTEST_TIMEOUT_S}s.",
                "remediation": [],
            }
        duration_ms = int(time.time() * 1000) - start_ms

        stdout = (proc.stdout or "") + (proc.stderr or "")
        return {
            "stdout": stdout,
            "returncode": proc.returncode,
            "passed": proc.returncode == 0,
            "duration_ms": duration_ms,
        }


def _run_playwright_js(script: str) -> dict:
    # Project root is the parent of the services/ directory.
    # npx must run from here so it resolves @playwright/test from node_modules.
    project_root = Path(__file__).parent.parent

    with tempfile.TemporaryDirectory(dir=project_root) as tmpdir:
        tmppath = Path(tmpdir)
        spec_path = tmppath / "test_generated.spec.js"
        config_path = tmppath / "playwright.config.js"

        spec_path.write_text(script, encoding="utf-8")
        # Config injects testDir so no spec path argument is needed on the CLI.
        config_path.write_text(_build_playwright_config(str(tmppath)), encoding="utf-8")

        # npx on Windows is a .cmd file — use shell=True.
        # No spec path argument: testDir in the config handles discovery.
        # stdin=DEVNULL prevents npx from hanging on interactive install prompts.
        config_fwd = str(config_path).replace("\\", "/")
        cmd = f'npx playwright test --config "{config_fwd}" --reporter=list'
        start_ms = int(time.time() * 1000)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=_PLAYWRIGHT_TIMEOUT_S,
                cwd=str(project_root),
                shell=True,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return {
                "error": f"Test execution timed out after {_PLAYWRIGHT_TIMEOUT_S}s.",
                "remediation": [],
            }
        duration_ms = int(time.time() * 1000) - start_ms

        stdout = (proc.stdout or "") + (proc.stderr or "")
        return {
            "stdout": stdout,
            "returncode": proc.returncode,
            "passed": proc.returncode == 0,
            "duration_ms": duration_ms,
        }
