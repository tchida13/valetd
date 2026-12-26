import pytest

from valetd.attachments import MAX_TOTAL_CHARS, download, inline_files


def text_file(**kw):
    return {
        "name": "a.txt",
        "mimetype": "text/plain",
        "size": 5,
        "url_private_download": "u",
        **kw,
    }


def test_text_files_are_inlined_and_others_noted():
    messages = [
        {"ts": "1", "text": "見て", "files": [text_file(), text_file(mimetype="image/png")]}
    ]
    got = inline_files(messages, lambda url: "hello")[0]["text"]
    assert got.startswith("見て")
    assert "hello" in got
    assert "テキスト以外" in got


def test_total_budget_favours_the_newest_message():
    messages = [{"ts": t, "text": "", "files": [text_file()]} for t in "12"]
    old, new = inline_files(messages, lambda url: "x" * MAX_TOTAL_CHARS)
    assert "省略" in old["text"]
    assert "x" * MAX_TOTAL_CHARS in new["text"]


def test_failed_download_and_foreign_hosts():
    def fail(url):
        raise OSError

    messages = [{"ts": "1", "text": "", "files": [text_file()]}]
    assert "読み込めません" in inline_files(messages, fail)[0]["text"]
    with pytest.raises(ValueError):
        download("https://example.com/x", "token")
