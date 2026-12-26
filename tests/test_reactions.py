import pytest

from valetd import bot

THREAD = [
    {"ts": "1.0", "user": "U1", "text": "q"},
    {"ts": "2.0", "user": "UBOT", "text": "a", "thread_ts": "1.0"},
]


def reaction(name, user="U1", ts="2.0"):
    return {
        "reaction": name,
        "user": user,
        "item_user": "UBOT",
        "item": {"type": "message", "channel": "C1", "ts": ts},
    }


@pytest.fixture
def thread(env):
    env.slack.replies = THREAD
    env.slack.chat_delete = lambda **kw: env.slack.calls.append(("delete", kw))
    return env


def test_asker_can_regenerate(thread):
    bot.on_reaction(reaction("repeat"))
    updates = thread.slack.of("update")
    assert [u["markdown_text"] for u in updates] == ["…考え中", "answer"]
    assert [m["role"] for m in thread.llm.requests[0]["messages"]] == ["system", "user"]


def test_asker_can_delete_but_others_cannot(thread):
    bot.on_reaction(reaction("wastebasket", user="U2"))
    assert thread.slack.of("delete") == []
    bot.on_reaction(reaction("wastebasket"))
    assert thread.slack.of("delete") == [{"channel": "C1", "ts": "2.0"}]


def test_other_reactions_and_other_peoples_messages_are_ignored(thread):
    bot.on_reaction(reaction("eyes"))
    bot.on_reaction({**reaction("repeat"), "item_user": "U1"})
    assert thread.slack.calls == []
