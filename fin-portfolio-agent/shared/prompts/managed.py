"""Runtime system prompt: each part comes from Langfuse (`fin-agent/<part>`) when available.

The assembled prompt is refreshed once per turn (cheap: parts are cached for a few minutes)
and every part falls back to the built-in text, so a Langfuse outage never breaks a chat.
"""
from __future__ import annotations

import asyncio
import logging

from shared.core.config import settings
from shared.observability.prompt_store import fetch_prompt_text
from shared.prompts.router import (
    GENERAL,
    GENERAL_DOMAIN_TEXT,
    GENERAL_PART,
    ROUTED_BASE_PART,
    ROUTED_BASE_TEXT,
    WRITE_DOMAINS,
    compose_routed_prompt,
)
from shared.prompts.system import (
    BASE_PART,
    BASE_TEXT,
    DOMAIN_PARTS,
    DOMAIN_TEXT,
    PART_NAME_PREFIX,
    WRITES_PART,
    WRITES_TEXT,
    compose_system_prompt,
    enabled_domains,
)

logger = logging.getLogger(__name__)

WRITES_DISABLED_NOTICE = (
    "\n\nWRITE ACCESS IS OFF: you can only read data right now. You cannot create "
    "journal entries, place paper or real orders, or change portfolios or baskets. "
    "If the user asks for any of these, say clearly that writing is not enabled yet, "
    "give the read-only information you can, and do NOT offer or ask to confirm "
    "any write action."
)


def _builtin() -> str:
    keys = enabled_domains(settings.ENABLE_PORTFOLIO_ANALYSIS, settings.ENABLE_API_TESTING)
    writes = WRITES_TEXT if settings.AI_WRITE_TOOLS_ENABLED else None
    prompt = compose_system_prompt(
        base=BASE_TEXT, domains=[DOMAIN_TEXT[k] for k in keys], writes=writes
    )
    return prompt if settings.AI_WRITE_TOOLS_ENABLED else prompt + WRITES_DISABLED_NOTICE


_current: str = _builtin()


def current_system_prompt() -> str:
    """Last assembled prompt (sync; safe to call inside graph nodes)."""
    return _current


async def refresh_system_prompt() -> str:
    """Rebuild the prompt from Langfuse parts (falling back per part) and remember it."""
    global _current
    keys = enabled_domains(settings.ENABLE_PORTFOLIO_ANALYSIS, settings.ENABLE_API_TESTING)
    writes_on = settings.AI_WRITE_TOOLS_ENABLED
    names = [BASE_PART] + [DOMAIN_PARTS[k] for k in keys] + ([WRITES_PART] if writes_on else [])
    fallbacks = [BASE_TEXT] + [DOMAIN_TEXT[k] for k in keys] + ([WRITES_TEXT] if writes_on else [])
    try:
        texts = await asyncio.gather(
            *(fetch_prompt_text(f"{PART_NAME_PREFIX}{n}", fb) for n, fb in zip(names, fallbacks))
        )
    except Exception as exc:  # defensive: fetch_prompt_text never raises, but never break a turn
        logger.warning("System prompt refresh failed (%s) — keeping previous prompt", exc)
        return _current
    base, rest = texts[0], list(texts[1:])
    writes = rest.pop() if writes_on else None
    prompt = compose_system_prompt(base=base, domains=rest, writes=writes)
    _current = prompt if writes_on else prompt + WRITES_DISABLED_NOTICE
    return _current


async def routed_system_prompt(domain: str) -> str:
    """Tool-free base + ONE domain prompt (+ write rules for write domains). Parts come from Langfuse with fallback."""
    writes_on = settings.AI_WRITE_TOOLS_ENABLED and domain in WRITE_DOMAINS
    try:
        base = await fetch_prompt_text(f"{PART_NAME_PREFIX}{ROUTED_BASE_PART}", ROUTED_BASE_TEXT)
        if domain == GENERAL:
            dom = await fetch_prompt_text(f"{PART_NAME_PREFIX}{GENERAL_PART}", GENERAL_DOMAIN_TEXT)
        else:
            dom = await fetch_prompt_text(f"{PART_NAME_PREFIX}{DOMAIN_PARTS[domain]}", DOMAIN_TEXT[domain])
        writes = await fetch_prompt_text(f"{PART_NAME_PREFIX}{WRITES_PART}", WRITES_TEXT) if writes_on else None
    except Exception as exc:  # defensive: never break a turn
        logger.warning("Routed prompt fetch failed (%s) - using built-in parts", exc)
        base, dom = ROUTED_BASE_TEXT, (GENERAL_DOMAIN_TEXT if domain == GENERAL else DOMAIN_TEXT[domain])
        writes = WRITES_TEXT if writes_on else None
    prompt = compose_routed_prompt(base=base, domain_text=dom, writes=writes)
    if not settings.AI_WRITE_TOOLS_ENABLED and domain in WRITE_DOMAINS:
        prompt += WRITES_DISABLED_NOTICE
    return prompt


async def router_template() -> str:
    """Router prompt template from Langfuse (`fin-agent/router-base`), built-in text on any failure."""
    from shared.prompts.router import ROUTER_PART, ROUTER_TEXT

    try:
        return await fetch_prompt_text(f"{PART_NAME_PREFIX}{ROUTER_PART}", ROUTER_TEXT)
    except Exception:  # never break a turn
        return ROUTER_TEXT
