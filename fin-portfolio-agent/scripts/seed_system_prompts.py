"""Upsert the modular fin-agent system prompt parts into Langfuse.

Creates/updates fin-agent/system-base, fin-agent/system-writes and fin-agent/domain-*.
(The legacy chat-type fin-agent/finance-system prompt is not touched.)
Each run creates a NEW version per prompt. Credentials come from the environment
(LANGFUSE_HOST / LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY). Use --dry-run to preview.
"""

from __future__ import annotations

import argparse
import base64
import os
import sys
from pathlib import Path

import httpx

# Snapshot before importing settings: the agent .env loader overrides os.environ.
_ENV = {k: os.environ.get(k, "").strip() for k in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")}

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.prompts.system import (  # noqa: E402
    BASE_PART,
    BASE_TEXT,
    DOMAIN_PARTS,
    DOMAIN_TEXT,
    PART_NAME_PREFIX,
    PROMPT_VERSION,
    WRITES_PART,
    WRITES_TEXT,
)


def _items() -> list[tuple[str, str]]:
    items = [(f"{PART_NAME_PREFIX}{BASE_PART}", BASE_TEXT)]
    items += [(f"{PART_NAME_PREFIX}{DOMAIN_PARTS[k]}", DOMAIN_TEXT[k]) for k in DOMAIN_PARTS]
    items.append((f"{PART_NAME_PREFIX}{WRITES_PART}", WRITES_TEXT))
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed modular system prompts to Langfuse")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--label", action="append", default=None, help="default: prod + latest")
    args = parser.parse_args()
    labels = args.label or ["prod", "latest"]

    if args.dry_run:
        for name, text in _items():
            print(f"{name} v{PROMPT_VERSION} labels={labels} ({len(text)} chars)")
        return 0

    if not all(_ENV.values()):
        raise SystemExit("Set LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY in the environment")
    host = _ENV["LANGFUSE_HOST"].rstrip("/")
    auth = base64.b64encode(f"{_ENV['LANGFUSE_PUBLIC_KEY']}:{_ENV['LANGFUSE_SECRET_KEY']}".encode()).decode()
    for name, text in _items():
        resp = httpx.post(
            f"{host}/api/public/v2/prompts",
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
            json={
                "name": name,
                "prompt": text,
                "labels": labels,
                "config": {"promptId": "fin-agent-system", "version": PROMPT_VERSION},
            },
            timeout=30.0,
        )
        if resp.status_code not in (200, 201):
            raise SystemExit(f"{name}: upsert failed [{resp.status_code}] {resp.text[:300]}")
        print(f"OK {name} version={resp.json().get('version', '?')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
