import asyncio

import pytest

from shared.core.config import settings
from shared.observability import prompt_store
from shared.prompts import managed
from shared.prompts.system import BASE_TEXT, DOMAIN_TEXT, WRITES_TEXT, get_system_prompt


def test_builtin_prompt_has_no_unresolved_placeholders():
    text = get_system_prompt(True, True, True)
    assert "{{" not in text and "}}" not in text
    for key in ("portfolio", "market", "trade", "analysis", "basket", "journal", "api-testing"):
        assert DOMAIN_TEXT[key] in text


def test_writes_section_only_when_enabled_and_before_security():
    on = get_system_prompt(True, False, True)
    off = get_system_prompt(True, False, False)
    assert WRITES_TEXT in on and WRITES_TEXT not in off
    assert on.index(WRITES_TEXT) < on.index("SECURITY:")
    assert "never ask for it" in on  # basket amount must not be requested


@pytest.mark.asyncio
async def test_refresh_falls_back_to_builtin_when_langfuse_disabled(monkeypatch):
    monkeypatch.setattr(settings, "LANGFUSE_ENABLED", False)
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    prompt_store.clear_cache()
    out = await managed.refresh_system_prompt()
    assert out == get_system_prompt(settings.ENABLE_PORTFOLIO_ANALYSIS, settings.ENABLE_API_TESTING, True)
    assert managed.current_system_prompt() == out


@pytest.mark.asyncio
async def test_langfuse_part_overrides_builtin_and_failure_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    seen = []

    async def fake_fetch(name, fallback):
        seen.append(name)
        if name == "fin-agent/system-base":
            return BASE_TEXT.replace("advanced Financial Intelligence Agent", "CUSTOM Agent")
        return fallback

    monkeypatch.setattr(managed, "fetch_prompt_text", fake_fetch)
    out = await managed.refresh_system_prompt()
    assert "CUSTOM Agent" in out
    assert "fin-agent/system-writes" in seen and "fin-agent/domain-basket" in seen
    assert WRITES_TEXT in out and "{{" not in out


@pytest.mark.asyncio
async def test_writes_off_appends_disabled_notice(monkeypatch):
    monkeypatch.setattr(settings, "LANGFUSE_ENABLED", False)
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    prompt_store.clear_cache()
    out = await managed.refresh_system_prompt()
    assert managed.WRITES_DISABLED_NOTICE in out and WRITES_TEXT not in out
