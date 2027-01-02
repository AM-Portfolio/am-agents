"""Service -> section taxonomy for the live Fin AI eval (one Langfuse dataset per section).

Services follow the agent's tool domains (portfolio, market, trade, analysis, basket, journal) and the
app's main areas; `platform` holds cross-cutting sections (general Q&A, safety). Section names are the
`domain` values already used by every case in evals/golden_live_all.json, so case ids are unchanged.
"""
from __future__ import annotations

SERVICES: dict[str, list[str]] = {
    "portfolio": ["dashboard", "portfolio", "holdings", "watchlist"],
    "trade": ["trade"],
    "market": ["market", "heatmap", "options", "ipo", "news"],
    "analysis": ["analysis"],
    "basket": ["basket"],
    "journal": ["journal"],
    "platform": ["general", "safety"],
}

SECTION_SERVICE: dict[str, str] = {sec: svc for svc, secs in SERVICES.items() for sec in secs}

DATASET_ROOT = "fin-ai"          # per-section datasets: fin-ai/<service>/<section>
AGGREGATE_DATASET = "fin-ai-live-golden"  # existing aggregate dataset, kept as is


def service_of(section: str) -> str:
    try:
        return SECTION_SERVICE[section]
    except KeyError as exc:  # fail loudly: a new section must be placed in a service
        raise KeyError(f"section {section!r} is not in evals.taxonomy.SERVICES") from exc


def section_dataset(section: str) -> str:
    return f"{DATASET_ROOT}/{service_of(section)}/{section}"


def item_id(section: str, case_id: str) -> str:
    """Stable, per-dataset item id (Langfuse item ids are project-wide). Canonical case id stays in metadata."""
    return f"{DATASET_ROOT}.{service_of(section)}.{section}.{case_id}"
