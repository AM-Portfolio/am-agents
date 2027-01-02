"""Optional LLM-as-a-judge for the live Fin AI eval (semantic checks only, scored separately).

Off by default. Enable with `--llm-judge` (or EVAL_LLM_JUDGE=1). Config, rubric and calibration
examples live in evals/judge_config.json. The judge sees only the user prompt and the answer with
numbers, emails and ids masked, so no account figures or personal data are sent to the model.

Endpoint (env only, never printed): EVAL_JUDGE_BASE_URL (OpenAI-compatible, e.g. the dev LiteLLM),
EVAL_JUDGE_API_KEY, optional EVAL_JUDGE_MODEL.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

import httpx

CONFIG_PATH = Path(__file__).parent / "judge_config.json"

_NUM = re.compile(r"(?<![A-Za-z])[₹$]?\s?\d[\d,]*(?:\.\d+)?%?")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sanitize(text: str, cfg: dict[str, Any]) -> str:
    s = cfg.get("sanitize", {})
    out = str(text or "")
    if s.get("mask_uuids", True):
        out = _UUID.sub("<id>", out)
    if s.get("mask_emails", True):
        out = _EMAIL.sub("<email>", out)
    if s.get("mask_numbers", True):
        out = _NUM.sub("<num>", out)
    return out[: int(s.get("max_chars", 1800))]


def parse_judge_json(content: str) -> dict[str, Any]:
    text = (content or "").strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b <= a:
        raise ValueError("no JSON object in judge output")
    return json.loads(text[a : b + 1])


def _clamp01(v: Any) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.0


class LLMJudge:
    """Calls an OpenAI-compatible chat endpoint. `call` can be injected for tests."""

    def __init__(self, cfg: dict[str, Any] | None = None,
                 call: Callable[[str, str], str] | None = None) -> None:
        self.cfg = cfg or load_config()
        j = self.cfg["judge"]
        self.model = os.getenv(j.get("model_env", "EVAL_JUDGE_MODEL"), "").strip() or j["default_model"]
        self.calls = 0
        self.errors = 0
        self.latency_s = 0.0
        self._call = call or self._http_call
        self._http: httpx.Client | None = None

    @classmethod
    def from_env(cls) -> "LLMJudge":
        if not (os.getenv("EVAL_JUDGE_BASE_URL") and os.getenv("EVAL_JUDGE_API_KEY")):
            raise SystemExit("--llm-judge needs EVAL_JUDGE_BASE_URL and EVAL_JUDGE_API_KEY (dev endpoint).")
        return cls()

    def _http_call(self, system: str, user: str, max_tokens: int | None = None) -> str:
        if self._http is None:
            base = os.environ["EVAL_JUDGE_BASE_URL"].rstrip("/")
            self._http = httpx.Client(base_url=base, timeout=60,
                                      headers={"Authorization": "Bearer " + os.environ["EVAL_JUDGE_API_KEY"]})
        j = self.cfg["judge"]
        r = self._http.post("/chat/completions", json={
            "model": self.model, "temperature": j.get("temperature", 0.0),
            "max_tokens": max_tokens or j.get("max_tokens", 1500),
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        })
        r.raise_for_status()
        msg = r.json()["choices"][0]["message"]
        # Reasoning models may leave `content` empty when the budget ran out while thinking.
        return str(msg.get("content") or msg.get("reasoning_content") or "")

    def score(self, user_request: str, answer: str) -> dict[str, Any]:
        """Returns {score, reason, latency_s} or {error}. Never raises (a judge must not break a run)."""
        j = self.cfg["judge"]
        user = json.dumps({"USER_REQUEST": sanitize(user_request, self.cfg),
                           "ASSISTANT_ANSWER": sanitize(answer, self.cfg)}, ensure_ascii=False)
        t0 = time.time()
        self.calls += 1
        try:
            try:
                parsed = parse_judge_json(self._call(j["instructions"], user))
            except ValueError:
                # Reasoning model ran out of tokens before answering: retry once with a bigger budget.
                if self._call != self._http_call:
                    raise
                parsed = parse_judge_json(self._http_call(j["instructions"], user,
                                                          max_tokens=int(j.get("retry_max_tokens", 4000))))
        except Exception as exc:  # noqa: BLE001 - report, do not crash the eval run
            self.errors += 1
            return {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}
        finally:
            self.latency_s += time.time() - t0
        return {"score": _clamp01(parsed.get("score")), "reason": str(parsed.get("reason") or "")[:300],
                "latency_s": round(time.time() - t0, 2)}

    def calibrate(self) -> dict[str, Any]:
        """Run the judge on labelled examples. Trust its scores only if agreement is high."""
        cal = self.cfg["calibration"]
        tol = float(cal["tolerance"])
        rows, agree = [], 0
        for ex in cal["examples"]:
            res = self.score(ex["user_request"], ex["answer"])
            got = res.get("score")
            ok = got is not None and abs(got - float(ex["expected"])) <= tol
            agree += 1 if ok else 0
            rows.append({"id": ex["id"], "expected": ex["expected"], "got": got, "ok": ok,
                         "reason": res.get("reason") or res.get("error")})
        n = len(rows)
        return {"agreement": round(agree / n, 3) if n else 0.0, "agreed": agree, "total": n,
                "tolerance": tol, "rows": rows}
