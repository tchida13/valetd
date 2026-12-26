from valetd import bot
from valetd.config import Config


def msg(ts, user, text, **kw):
    return {"ts": ts, "user": user, "text": text, **kw}


def event(ts="1.0", text="hi", **kw):
    return {"channel": "C1", "user": "U1", "ts": ts, "text": text, **kw}


def test_mention_replies_in_thread(env):
    env.slack.replies = [msg("1.0", "U1", "<@UBOT> hi")]
    bot.on_mention(event(text="<@UBOT> hi"), env.say)
    assert env.say.calls[0]["thread_ts"] == "1.0"
    assert env.slack.of("update")[0]["markdown_text"] == "answer"


def test_channel_message_outside_thread_is_ignored(env):
    bot.on_message(event(), env.say)
    assert env.say.calls == []


def test_followup_only_where_bot_participated(env):
    env.slack.replies = [msg("1.0", "U1", "q"), msg("2.0", "U1", "more")]
    bot.on_message(event("2.0", thread_ts="1.0"), env.say)
    assert env.say.calls == []
    env.slack.replies.insert(1, msg("1.5", "UBOT", "a"))
    bot.on_message(event("2.0", thread_ts="1.0"), env.say)
    assert len(env.say.calls) == 1


def test_bot_messages_are_ignored(env):
    bot.on_message(event(channel_type="im", bot_id="B1"), env.say)
    assert env.say.calls == []


def test_llm_error_is_reported(env, monkeypatch):
    def boom(**kw):
        raise RuntimeError("down")

    monkeypatch.setattr(env.llm.chat.completions, "create", boom)
    assert bot.complete([{"role": "user", "content": "q"}], "t").startswith(":warning:")


def test_config_from_env():
    cfg = Config.from_env({"SYSTEM_PROMPT": "p", "LANGUAGE_GUARD": "", "MAX_HISTORY": "5"})
    assert (cfg.system_prompt, cfg.max_history, cfg.sampling["temperature"]) == ("p", 5, 0.7)
    assert Config.from_env({}).system_prompt.startswith("You are a helpful assistant.\n")


def test_long_thread_keeps_parent_and_newest_messages(env, monkeypatch):
    thread = [msg(f"{i}.0", "U1", f"m{i}") for i in range(1, 451)]

    def replies(channel, ts, limit, cursor, latest):
        start = int(cursor or 0)
        more = str(start + limit) if start + limit < len(thread) else ""
        return {
            "messages": thread[start : start + limit],
            "response_metadata": {"next_cursor": more},
        }

    monkeypatch.setattr(env.slack, "conversations_replies", replies)
    got = bot.fetch_replies("C1", "1.0")
    assert len(got) == 30
    assert [m["text"] for m in got[:2]] == ["m1", "m422"]
    assert got[-1]["text"] == "m450"


def test_dm_with_mention_or_attachment_is_answered_once(env):
    for extra in [{"text": "<@UBOT> hi"}, {"subtype": "file_share"}]:
        env.say.calls.clear()
        env.slack.replies = [msg("1.0", "U1", extra.get("text", "see file"))]
        bot.on_message(event(channel_type="im", **extra), env.say)
        assert len(env.say.calls) == 1


def test_broadcast_reply_is_followed_up_and_edits_are_ignored(env):
    env.slack.replies = [msg("1.0", "U1", "q"), msg("1.5", "UBOT", "a"), msg("2.0", "U1", "b")]
    bot.on_message(event("2.0", thread_ts="1.0", subtype="message_changed"), env.say)
    assert env.say.calls == []
    bot.on_message(event("2.0", thread_ts="1.0", subtype="thread_broadcast"), env.say)
    assert len(env.say.calls) == 1


def test_channel_mention_is_left_to_app_mention(env):
    bot.on_message(event("2.0", "<@UBOT> hi", thread_ts="1.0"), env.say)
    assert env.say.calls == []
