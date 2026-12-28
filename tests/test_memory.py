import pytest

from valetd import bot, memory
from valetd.config import Config


@pytest.fixture
def state(env, monkeypatch, tmp_path):
    monkeypatch.setattr(bot, "STATE_DIR", tmp_path)
    return env


def say_dm(env, text, user="U1"):
    env.slack.replies = [{"ts": "1.0", "user": user, "text": text}]
    event = {"channel": "D1", "channel_type": "im", "user": user, "ts": "1.0", "text": text}
    bot.on_message(event, env.say)


def test_remember_then_use_only_for_that_user(state):
    say_dm(state, "覚えて：コーヒーが好き")
    assert state.say.calls[-1]["text"] == "覚えました: コーヒーが好き"
    assert state.llm.requests == []
    say_dm(state, "おすすめは?")
    say_dm(state, "おすすめは?", user="U2")
    systems = [r["messages"][0]["content"] for r in state.llm.requests]
    assert "コーヒーが好き" in systems[0]
    assert "コーヒーが好き" not in systems[1]


def test_list_and_forget(state):
    say_dm(state, "覚えて: 犬を飼っている")
    say_dm(state, "記憶一覧")
    assert "犬を飼っている" in state.say.calls[-1]["text"]
    say_dm(state, "忘れて：犬", user="U2")
    assert "該当する記憶はありません" in state.say.calls[-1]["text"]
    say_dm(state, "忘れて：犬")
    assert bot.memory_store().load() == []


def test_ordinary_sentences_are_not_commands():
    for text in [
        "覚えてる?",
        "これは覚えて：ではなく文中",
        "忘れてしまった",
        "記憶一覧とは何ですか",
    ]:
        assert memory.parse_command(text) is None, text


def test_notion_pages_are_read_and_written(monkeypatch):
    calls = []

    def item(i, line):
        rich = [{"plain_text": line}]
        return {"id": i, "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": rich}}

    pages = [
        {"results": [item("a", "[U1] x")], "has_more": True, "next_cursor": "c"},
        {"results": [item("b", "手書き"), {"id": "p", "type": "paragraph"}], "has_more": False},
    ]

    def call(self, method, path, body=None):
        calls.append((method, path, body))
        return pages.pop(0) if method == "GET" else {}

    monkeypatch.setattr(memory.NotionMemory, "_call", call)
    store = memory.NotionMemory("t", "page")
    assert store.load() == [memory.Entry("a", "U1", "x"), memory.Entry("b", "", "手書き")]
    assert "start_cursor=c" in calls[1][1]
    store.add("U1", "y")
    assert calls[-1][2]["children"][0]["bulleted_list_item"]["rich_text"][0]["text"] == {
        "content": "[U1] y"
    }


def test_notion_settings():
    url = "https://www.notion.so/me/Memo-0123456789abcdef0123456789abcdef?pvs=4"
    cfg = Config.from_env({"NOTION_TOKEN": "t", "NOTION_PAGE_ID": url})
    assert cfg.notion_page_id == "0123456789abcdef0123456789abcdef"
    with pytest.raises(ValueError):
        Config.from_env({"NOTION_TOKEN": "t"})
