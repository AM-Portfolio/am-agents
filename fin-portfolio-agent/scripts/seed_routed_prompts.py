"""Publish the two-stage routing prompts to Langfuse under a NON-prod label (default: dev).

Creates/updates fin-agent/router-base, fin-agent/routed-base, fin-agent/domain-general, the domain-* parts and
system-writes from the built-in text. Refuses the `prod` label. Point an agent at them with
LANGFUSE_PROMPT_LABEL=dev. Credentials come from the environment and are never printed.
"""
from __future__ import annotations

import argparse
import base64
import os
import sys
from pathlib import Path

import httpx

_ENV = {k: os.environ.get(k, "").strip() for k in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")}
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.prompts.router import (  # noqa: E402
    GENERAL_DOMAIN_TEXT, GENERAL_PART, ROUTED_BASE_PART, ROUTED_BASE_TEXT, ROUTER_PART, ROUTER_TEXT,
)
from shared.prompts.system import DOMAIN_PARTS, DOMAIN_TEXT, PART_NAME_PREFIX, WRITES_PART, WRITES_TEXT  # noqa: E402


def _items() -> list[tuple[str, str]]:
    items = [(ROUTER_PART, ROUTER_TEXT), (ROUTED_BASE_PART, ROUTED_BASE_TEXT), (GENERAL_PART, GENERAL_DOMAIN_TEXT)]
    items += [(DOMAIN_PARTS[k], DOMAIN_TEXT[k]) for k in DOMAIN_PARTS if k in DOMAIN_TEXT and k != "api-testing"]
    items.append((WRITES_PART, WRITES_TEXT))
    return [(f"{PART_NAME_PREFIX}{n}", t) for n, t in items]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="dev")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.label.lower() in {"prod", "production"}:
        raise SystemExit("refusing to write the prod label")
    if a.dry_run:
        for n, t in _items():
            print(f"{n} label={a.label} ({len(t)} chars)")
        return 0
    if not all(_ENV.values()):
        raise SystemExit("Set LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY")
    host = _ENV["LANGFUSE_HOST"].rstrip("/")
    auth = base64.b64encode(f"{_ENV['LANGFUSE_PUBLIC_KEY']}:{_ENV['LANGFUSE_SECRET_KEY']}".encode()).decode()
    for n, t in _items():
        r = httpx.post(f"{host}/api/public/v2/prompts", headers={"Authorization": f"Basic {auth}"},
                       json={"name": n, "prompt": t, "labels": [a.label], "config": {"stage": "routed"}}, timeout=30)
        if r.status_code not in (200, 201):
            raise SystemExit(f"{n}: failed [{r.status_code}] {r.text[:200]}")
        print(f"OK {n} version={r.json().get('version')} label={a.label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
