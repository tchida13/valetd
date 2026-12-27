import pytest

from valetd import search
from valetd.config import Config


def test_ddgs_results_are_normalised(monkeypatch):
    class FakeDDGS:
        def __init__(self, **kw):
            pass

        def text(self, query, **kw):
            assert kw["backend"] == "yahoo"
            return [
                {"title": "t", "href": "https://example.com", "body": "b"},
                {"title": "x", "href": "javascript:1", "body": ""},
            ]

    monkeypatch.setattr(search, "DDGS", FakeDDGS)
    assert search.ddgs_search("q", "yahoo") == [
        {"title": "t", "url": "https://example.com", "snippet": "b"}
    ]


def test_provider_selection():
    assert Config.from_env({}).search_provider == ""
    assert Config.from_env({"BRAVE_API_KEY": "k"}).search_provider == "brave"
    assert Config.from_env({"SEARCH_PROVIDER": "ddgs"}).search_provider == "ddgs"
    for env in ({"SEARCH_PROVIDER": "other"}, {"SEARCH_PROVIDER": "brave"}):
        with pytest.raises(ValueError):
            Config.from_env(env)


def test_ddgs_is_retried_then_gives_up(monkeypatch):
    calls = []

    class Flaky:
        def __init__(self, **kw):
            pass

        def text(self, query, **kw):
            calls.append(query)
            if len(calls) != 2:
                raise RuntimeError("no results")
            return [{"href": "https://example.com"}]

    monkeypatch.setattr(search, "DDGS", Flaky)
    monkeypatch.setattr(search.time, "sleep", lambda s: None)
    assert len(search.ddgs_search("q", "yahoo")) == 1
    calls[:] = ["", ""]
    with pytest.raises(RuntimeError):
        search.ddgs_search("q", "yahoo")
