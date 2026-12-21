"""Deterministic eval checks for Fin Agents 2.0 (Phase 5.2).

Checks:
- Numerical grounding: every significant financial figure in an answer matches MCP JSON.
- RAG faithfulness: citations present and answer tokens grounded in retrieved RAG chunks.
"""
from __future__ import annotations

import re
from typing import Any

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])(?:₹\s*)?(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?:\s*%)?")
_TOKEN_RE = re.compile(r"[a-z0-9]{4,}")
_STOPWORDS = frozenset({
    "this", "that", "with", "from", "your", "have", "were", "been", "into",
    "over", "under", "about", "what", "when", "where", "which", "their",
    "there", "these", "those", "source", "rules", "listed", "equity",
})


def _extract_json_numbers(obj: Any) -> set[float]:
    nums: set[float] = set()
    if isinstance(obj, bool):
        return nums
    if isinstance(obj, (int, float)):
        nums.add(round(float(obj), 4))
    elif isinstance(obj, dict):
        for v in obj.values():
            nums.update(_extract_json_numbers(v))
    elif isinstance(obj, list):
        for item in obj:
            nums.update(_extract_json_numbers(item))
    return nums


def extract_answer_numbers(text: str) -> list[float]:
    out: list[float] = []
    for match in _NUMBER_RE.finditer(text or ""):
        raw = match.group(1).replace(",", "")
        try:
            out.append(round(float(raw), 4))
        except ValueError:
            continue
    return out


def check_number_grounding(
    answer_text: str,
    mcp_json: Any,
    *,
    tolerance: float = 0.01,
) -> tuple[bool, list[float]]:
    """Verify every number mentioned in answer_text appears in mcp_json (within tolerance)."""
    source_nums = _extract_json_numbers(mcp_json)
    answer_nums = extract_answer_numbers(answer_text)
    if not answer_nums:
        return True, []
    unmatched: list[float] = []
    for n in answer_nums:
        if not any(abs(n - s) <= max(tolerance, abs(s) * 1e-4) for s in source_nums):
            unmatched.append(n)
    return (len(unmatched) == 0), unmatched


def check_rag_faithfulness(
    answer_text: str,
    rag_sources: list[dict[str, Any]],
    *,
    min_overlap_ratio: float = 0.35,
) -> tuple[bool, str]:
    """Verify RAG answer cites at least one retrieved source and stays grounded in source text."""
    if not rag_sources:
        return False, "no_rag_sources"
    answer_lower = (answer_text or "").lower()
    if not answer_lower.strip():
        return False, "empty_answer"

    cited = any(
        (src.get("source") and src["source"].lower() in answer_lower)
        or (src.get("title") and src["title"].lower() in answer_lower)
        for src in rag_sources
    )
    if not cited:
        return False, "missing_citation"

    source_corpus = " ".join(
        f"{s.get('title', '')} {s.get('text', '')}" for s in rag_sources
    ).lower()
    source_tokens = set(_TOKEN_RE.findall(source_corpus)) - _STOPWORDS
    answer_tokens = set(_TOKEN_RE.findall(answer_lower)) - _STOPWORDS
    if not answer_tokens:
        return True, "ok"

    overlap = len(answer_tokens & source_tokens) / max(len(answer_tokens), 1)
    if overlap < min_overlap_ratio:
        return False, f"low_source_overlap:{overlap:.2f}"
    return True, "ok"
