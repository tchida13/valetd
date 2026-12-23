from valetd.history import PLACEHOLDER, build_thread, should_reply

ME = "UBOT"


def msg(ts, user, text, **kw):
    return {"ts": ts, "user": user, "text": text, **kw}


def test_strips_mention_and_roles():
    t = build_thread([msg("1.0", "U1", f"<@{ME}> hi"), msg("2.0", ME, "hello")], ME, "sys")
    assert [m["role"] for m in t.messages] == ["system", "user", "assistant"]
    assert t.messages[1]["content"] == "<@U1>: hi"
    assert t.bot_participated


def test_placeholder_and_empty_are_dropped():
    t = build_thread(
        [msg("1.0", "U1", "q"), msg("2.0", ME, PLACEHOLDER), msg("3.0", "U1", f"<@{ME}>")], ME, "s"
    )
    assert len(t.messages) == 2
    assert t.ends_with_user


def test_no_reply_when_thread_ends_with_assistant():
    # Reproduces #11: stale redelivered event, bot's answer is already the newest message.
    t = build_thread([msg("1.0", "U1", "q"), msg("2.0", ME, "a")], ME, "s")
    assert not should_reply(t, "1.0")


def test_only_newest_user_message_is_answered():
    t = build_thread([msg("1.0", "U1", "a"), msg("2.0", "U1", "b")], ME, "s")
    assert not should_reply(t, "1.0")
    assert should_reply(t, "2.0")
