from types import SimpleNamespace

from shared.mcp_ext import client as c


def _flag(result):
    return getattr(result, "isError", getattr(result, "is_error", False))


def test_both_sdk_spellings_are_understood():
    assert _flag(SimpleNamespace(isError=True)) is True
    assert _flag(SimpleNamespace(is_error=True)) is True
    assert _flag(SimpleNamespace(isError=False)) is False
    assert _flag(SimpleNamespace()) is False


def test_client_source_uses_the_tolerant_check():
    import inspect

    src = inspect.getsource(c)
    assert 'getattr(result, "isError"' in src and "result.is_error" not in src
