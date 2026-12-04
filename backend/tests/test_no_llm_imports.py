"""Guardrail: the deterministic engines must contain ZERO LLM execution steps.

Fails if deterministic/*.py imports (or from-imports) any LLM client or
general HTTP client library. Pure stdlib + networkx/numpy/pandas only.
"""
import ast
from pathlib import Path

BANNED_TOP_LEVEL = {
    "openai", "anthropic", "httpx", "requests", "aiohttp",
    "urllib3", "google", "cohere", "groq", "litellm", "langchain",
}


def _imports_of(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.append(node.module.split(".")[0])
    return found


def test_deterministic_has_no_llm_or_http_imports():
    det = Path(__file__).resolve().parent.parent / "deterministic"
    py_files = sorted(p for p in det.glob("*.py") if p.name != "__init__.py")
    assert py_files, "no deterministic engine modules found"
    violations: list[str] = []
    for p in py_files:
        for mod in _imports_of(p):
            if mod in BANNED_TOP_LEVEL:
                violations.append(f"{p.name}: imports banned module '{mod}'")
    assert not violations, (
        "deterministic/ must be pure algorithmic code — violations:\n"
        + "\n".join(violations)
    )
