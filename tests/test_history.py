from valetd.history import (
    EMPTY_TRUNCATED,
    PLACEHOLDER,
    TRUNCATED_NOTE,
    build_thread,
    finalize_reply,
    should_reply,
    split_message,
)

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


def test_split_short_text_is_single_chunk():
    assert split_message("hello", 100) == ["hello"]


def test_split_respects_limit_and_keeps_content():
    text = "\n\n".join(f"paragraph {i} " + "x" * 50 for i in range(40))
    chunks = split_message(text, 300)
    assert len(chunks) > 1
    assert all(len(c) <= 300 for c in chunks)
    assert "".join(c.replace("\n", "").replace(" ", "") for c in chunks) == text.replace(
        "\n", ""
    ).replace(" ", "")


def test_split_hard_cuts_text_without_breaks():
    chunks = split_message("a" * 1000, 300)
    assert all(len(c) <= 300 for c in chunks)
    assert sum(len(c) for c in chunks) == 1000


def test_split_balances_code_fences():
    text = "```\n" + "\n".join(f"line {i}" for i in range(200)) + "\n```"
    chunks = split_message(text, 300)
    assert len(chunks) > 1
    assert all(c.count("```") % 2 == 0 for c in chunks)


def test_finalize_marks_truncation():
    assert finalize_reply("abc", "length") == "abc" + TRUNCATED_NOTE


def test_finalize_explains_empty_truncation():
    assert finalize_reply("", "length") == EMPTY_TRUNCATED
    assert finalize_reply(None, "length") == EMPTY_TRUNCATED


def test_finalize_normal_and_empty():
    assert finalize_reply(" hi ", "stop") == "hi"
    assert finalize_reply("", "stop") == "(空の応答)"
