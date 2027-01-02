from shared.agents import finance_agent as fa


def test_notice_text_forbids_offering_writes():
    n = fa.WRITES_DISABLED_NOTICE
    assert "WRITE ACCESS IS OFF" in n
    assert "do NOT offer" in n


def test_prompt_has_notice_only_when_writes_off():
    from shared.core.config import settings
    has = fa.WRITES_DISABLED_NOTICE in fa.SYSTEM_PROMPT
    assert has == (not settings.AI_WRITE_TOOLS_ENABLED)
