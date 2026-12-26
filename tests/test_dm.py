from valetd import bot


def test_dm_uses_recent_history_and_replies_at_top_level(env):
    env.slack.replies = [
        {"ts": "10000.0", "user": "U1", "text": "名前はタロウ"},
        {"ts": "10001.0", "user": "UBOT", "text": "覚えました"},
        {"ts": "10002.0", "user": "U1", "text": "私の名前は?"},
    ]
    event = {"channel": "D1", "channel_type": "im", "user": "U1", "ts": "10002.0", "text": "?"}
    bot.on_message(event, env.say)
    assert env.say.calls[0]["thread_ts"] is None
    assert [m["role"] for m in env.llm.requests[0]["messages"]][1:] == ["user", "assistant", "user"]
    assert float(env.slack.of("history")[0]["oldest"]) == 10002.0 - 6 * 3600
