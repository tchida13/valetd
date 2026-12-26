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
    assert env.slack.of("update")[0]["text"] == "answer"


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
