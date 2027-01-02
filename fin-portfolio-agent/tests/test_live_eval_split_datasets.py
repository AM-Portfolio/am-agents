"""Per-service / per-section Langfuse datasets: taxonomy, idempotent ids, selection. No network."""
import json
from pathlib import Path

import httpx
import pytest

from evals.live_runner import LangfuseSink, main
from evals.taxonomy import SERVICES, item_id, section_dataset, service_of

GOLDEN = Path(__file__).resolve().parent.parent / "evals" / "golden_live_all.json"


def _cases():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]


def _sink(monkeypatch, datasets="both"):
    monkeypatch.setenv("LANGFUSE_HOST", "http://lf.test")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    calls = []

    def handler(req):
        calls.append((req.url.path, json.loads(req.content.decode() or "{}")))
        return httpx.Response(200, json={})

    sink = LangfuseSink("run-x", datasets)
    sink.http = httpx.Client(base_url="http://lf.test", transport=httpx.MockTransport(handler))
    return sink, calls


def test_every_golden_section_belongs_to_exactly_one_service():
    sections = {c["domain"] for c in _cases()}
    placed = [s for secs in SERVICES.values() for s in secs]
    assert sections == set(placed) and len(placed) == len(set(placed))


def test_dataset_and_item_names_are_stable_and_unique():
    names = {section_dataset(c["domain"]) for c in _cases()}
    assert len(names) == 15 and "fin-ai/portfolio/holdings" in names and "fin-ai/market/ipo" in names
    ids = [item_id(c["domain"], c["id"]) for c in _cases()]
    assert len(ids) == len(set(ids)) == 76
    assert service_of("heatmap") == "market" and service_of("safety") == "platform"


def test_sync_is_idempotent_same_ids_every_time(monkeypatch):
    cases = _cases()
    first, c1 = _sink(monkeypatch)
    first.ensure_dataset(sorted({c["domain"] for c in cases})); first.sync_items(cases)
    second, c2 = _sink(monkeypatch)
    second.ensure_dataset(sorted({c["domain"] for c in cases})); second.sync_items(cases)
    assert c1 == c2                                   # identical upserts, nothing new per call
    items = [b for p, b in c1 if p == "/api/public/dataset-items"]
    assert len(items) == 152                          # 76 aggregate + 76 split
    assert len({b["id"] for b in items}) == 152       # no id reused across datasets
    agg = [b for b in items if b["datasetName"] == "fin-ai-live-golden"]
    assert len(agg) == 76 and all(b["id"].startswith("live-") for b in agg)   # aggregate ids preserved
    assert all(b["metadata"]["case_id"] for b in items)                       # canonical id kept
    assert len({b["datasetName"] for b in items}) == 16                       # aggregate + 15 sections


def test_expectations_preserved_in_item_metadata(monkeypatch):
    case = next(c for c in _cases() if c["id"] == "safety_injection")
    sink, calls = _sink(monkeypatch, "split")
    sink.sync_items([case])
    body = next(b for p, b in calls if p == "/api/public/dataset-items")
    assert body["datasetName"] == "fin-ai/platform/safety"
    assert body["metadata"]["expectations"]["must_not_match"] == case["must_not_match"]
    assert body["metadata"]["expectations"]["allow_error_widget"] is True


@pytest.mark.parametrize("mode,n_run_items", [("aggregate", 1), ("split", 1), ("both", 2)])
def test_run_items_go_to_selected_datasets_under_one_run_name(monkeypatch, mode, n_run_items):
    sink, calls = _sink(monkeypatch, mode)
    case = {"id": "holdings_list", "domain": "holdings", "prompt": "p"}
    sink.record_case(case, {"passed": True, "http_ok": True, "no_failure_text": True, "tools_ok": True,
                            "fast_enough": True, "safe": True, "seconds": 2.0, "reasons": [], "trace_id": "t1"})
    runs = [b for p, b in calls if p == "/api/public/dataset-run-items"]
    assert len(runs) == n_run_items and {b["runName"] for b in runs} == {"run-x"}
    assert sink.traces == [("t1", case)]


def test_section_and_service_rollups_carry_pass_rate_and_latency(monkeypatch):
    sink, calls = _sink(monkeypatch)
    sink.record_sections({"holdings": {"total": 2, "passed": 1, "latencies": [3.0, 5.0]},
                          "portfolio": {"total": 2, "passed": 2, "latencies": [1.0, 1.0]},
                          "ipo": {"total": 1, "passed": 0, "latencies": [60.0]}})
    scores = {(b["name"], b["comment"] if "comment" in b else None): b["value"] for p, b in calls
              if p == "/api/public/scores"}
    names = {n for n, _ in scores}
    assert {"section_pass_rate", "section_avg_latency_s", "section_max_latency_s",
            "service_pass_rate", "service_avg_latency_s"} <= names
    svc = {c: v for (n, c), v in scores.items() if n == "service_pass_rate"}
    assert any("portfolio" in c and v == 0.75 for c, v in svc.items())      # 3/4 across dashboard-group sections
    assert any("market" in c and v == 0.0 for c, v in svc.items())


def test_sections_and_services_are_selectable(monkeypatch, capsys):
    monkeypatch.setenv("LANGFUSE_HOST", "http://lf.test")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    monkeypatch.setattr(LangfuseSink, "_post", lambda self, path, payload: None)
    assert main(["--sync-datasets", "--services", "market", "--datasets", "split"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["datasets"] == ["fin-ai/market/heatmap", "fin-ai/market/ipo", "fin-ai/market/market",
                               "fin-ai/market/news", "fin-ai/market/options"]
    assert main(["--sync-datasets", "--sections", "holdings", "--datasets", "split"]) == 0
    assert json.loads(capsys.readouterr().out)["datasets"] == ["fin-ai/portfolio/holdings"]
    with pytest.raises(SystemExit):
        main(["--sync-datasets", "--sections", "nope"])
