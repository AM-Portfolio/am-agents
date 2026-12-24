"""Upsert the four online-eval judge prompts (fin-agent/judge-*) into Langfuse.

Each run creates a NEW prompt version per judge, so edits in the Langfuse UI and re-seeds
stay versioned. Use --dry-run to preview without writing.
"""

from __future__ import annotations

import argparse
import base64
import os
import sys
from pathlib import Path

import httpx

# Snapshot before importing settings: the agent .env loader overrides os.environ.
_ENV_CREDS = {k: os.environ.get(k, "").strip() for k in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")}

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed_prompt_to_langfuse import _load_creds  # noqa: E402
from shared.observability.judge_prompts import JUDGES, PROMPT_PREFIX  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed judge prompts to Langfuse")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--label", action="append", default=None, help="default: prod + latest")
    args = parser.parse_args()
    labels = args.label or ["prod", "latest"]

    if args.dry_run:
        for name, (weight, text) in JUDGES.items():
            print(f"{PROMPT_PREFIX}{name} weight={weight} labels={labels} ({len(text)} chars)")
        return 0

    if all(_ENV_CREDS.values()):
        host, pk, sk = _ENV_CREDS["LANGFUSE_HOST"].rstrip("/"), _ENV_CREDS["LANGFUSE_PUBLIC_KEY"], _ENV_CREDS["LANGFUSE_SECRET_KEY"]
    else:
        host, pk, sk = _load_creds()
    auth = base64.b64encode(f"{pk}:{sk}".encode()).decode()
    for name, (weight, text) in JUDGES.items():
        resp = httpx.post(
            f"{host}/api/public/v2/prompts",
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
            json={
                "name": f"{PROMPT_PREFIX}{name}",
                "prompt": text,
                "labels": labels,
                "config": {"weight": weight, "kind": "online-eval-judge"},
            },
            timeout=30.0,
        )
        if resp.status_code not in (200, 201):
            raise SystemExit(f"{name}: Langfuse upsert failed [{resp.status_code}] {resp.text[:300]}")
        print(f"OK {PROMPT_PREFIX}{name} version={resp.json().get('version', '?')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
