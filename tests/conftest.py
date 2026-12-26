from types import SimpleNamespace

import pytest
from fakes import FakeLLM, FakeSay, FakeSlack

from valetd import bot
from valetd.config import Config


@pytest.fixture
def env(monkeypatch):
    """bot.py wired to fakes: env.slack, env.llm, env.say."""
    slack, llm = FakeSlack(), FakeLLM()
    monkeypatch.setattr(bot, "app", SimpleNamespace(client=slack))
    monkeypatch.setattr(bot, "llm", llm)
    monkeypatch.setattr(bot, "cfg", Config())
    monkeypatch.setattr(bot, "_bot_user_id", None)
    return SimpleNamespace(slack=slack, llm=llm, say=FakeSay())
