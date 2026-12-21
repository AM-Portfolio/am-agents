"""Tests for Phase 0.3 — 30-prompt starter eval set across 5 read domains."""

from evals.runner import REQUIRED_DOMAINS, load_dataset, run_offline_eval


def test_starter_eval_dataset_has_30_prompts_across_5_domains():
    cases = load_dataset()
    assert len(cases) == 30
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "Duplicate eval case IDs found"

    domains = {c["domain"] for c in cases}
    assert domains == REQUIRED_DOMAINS


def test_starter_eval_baseline_cases_pass(monkeypatch):
    from shared.core.config import settings

    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    report = run_offline_eval()
    assert report["total"] == 30
    assert report["baseline_total"] == 24
    assert report["baseline_passed"] == 24, [
        r for r in report["results"] if r["phase"] == "baseline" and not r["passed"]
    ]
    assert report["passed"] == 30, [
        r for r in report["results"] if not r["passed"]
    ]
