from types import SimpleNamespace

import pytest

from valetd import bot, improve
from valetd.config import Config


def ask(env, monkeypatch, text, user="U1"):
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(stdout="https://github.com/o/r/issues/1\\n")

    monkeypatch.setattr(improve.subprocess, "run", run)
    env.slack.replies = [{"ts": "1.0", "user": user, "text": text}]
    bot.respond("C1", "1.0", "1.0", env.say)
    return calls


@pytest.fixture
def owner(env, monkeypatch):
    monkeypatch.setattr(bot, "cfg", Config(owner_user_id="U1", github_repo="o/r"))
    return env


def test_owner_request_becomes_an_issue(owner, monkeypatch):
    ((args, kwargs),) = ask(owner, monkeypatch, "改善：目次に @someone 番号を付ける")
    assert args[:3] == ["gh", "issue", "create"]
    assert "@" not in args[args.index("--title") + 1]
    assert "~~~~text" in kwargs["input"]
    assert "issues/1" in owner.say.calls[-1]["text"]


def test_others_cannot_create_issues(owner, monkeypatch):
    assert ask(owner, monkeypatch, "改善：x", user="U2") == []


def test_disabled_without_an_owner(env, monkeypatch):
    assert ask(env, monkeypatch, "改善：x") == []


@pytest.mark.parametrize("text", ["xoxb-1-2", "a@example.com", "x" * 2001])
def test_unpublishable_requests_are_refused(owner, monkeypatch, text):
    assert ask(owner, monkeypatch, f"改善：{text}") == []
