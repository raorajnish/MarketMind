"""Deterministic computation engines — pure algorithmic logic, zero LLM.

This package must never import LLM clients (openai, anthropic, httpx, ...).
Enforced by tests/test_no_llm_imports.py.
"""
from collections.abc import Iterable, Mapping


def normalize_terms(entries: Iterable[object]) -> list[str]:
    """Extract display terms from text or structured agent output."""
    fields = ("keyword", "term", "phrase", "trend", "topic", "title", "name", "label")
    terms: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        if isinstance(entry, Mapping):
            candidates = (entry.get(field) for field in fields)
            entry = next((value for value in candidates if isinstance(value, str) and value.strip()), "")
        if not isinstance(entry, str):
            continue
        term = entry.strip()
        if term and term.casefold() not in seen:
            seen.add(term.casefold())
            terms.append(term)
    return terms
