from valetd import bot
from valetd.history import STREAMING_SUFFIX, build_thread


def test_partial_text_is_shown_then_replaced(env, monkeypatch):
    monkeypatch.setattr(bot, "STREAM_INTERVAL", 0)
    env.llm.content = "abc"
    env.slack.replies = [{"ts": "1.0", "user": "U1", "text": "q"}]
    bot.respond("C1", "1.0", "1.0", env.say)
    texts = [u["markdown_text"] for u in env.slack.of("update")]
    assert texts == [
        "a" + STREAMING_SUFFIX,
        "ab" + STREAMING_SUFFIX,
        "abc" + STREAMING_SUFFIX,
        "abc",
    ]


def test_unfinished_replies_are_not_history():
    messages = [{"ts": "1", "user": "UBOT", "text": "途中" + STREAMING_SUFFIX}]
    assert len(build_thread(messages, "UBOT", "s").messages) == 1
