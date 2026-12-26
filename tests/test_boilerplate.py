from valetd.history import EMPTY_TRUNCATED, TRUNCATED_NOTE, build_thread


def test_bot_notices_are_not_fed_back_to_the_model():
    messages = [
        {"ts": "1", "user": "U1", "text": ":warning: is this emoji ok?"},
        {"ts": "2", "user": "UBOT", "text": ":warning: LLM呼び出しに失敗しました: `x`"},
        {"ts": "3", "user": "UBOT", "text": EMPTY_TRUNCATED},
        {"ts": "4", "user": "UBOT", "text": "途中まで" + TRUNCATED_NOTE},
    ]
    got = build_thread(messages, "UBOT", "s").messages
    assert [m["content"] for m in got[1:]] == ["<@U1>: :warning: is this emoji ok?", "途中まで"]
