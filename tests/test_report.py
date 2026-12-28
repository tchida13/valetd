from datetime import datetime

from valetd import bot, report


def test_saved_page_is_inert_and_stays_in_the_directory(tmp_path):
    markdown = "# 題\n<script>x()</script>\n![a](https://e.example/?q=secret)\n[b](javascript:x)"
    path = report.save(tmp_path, markdown, "../../etc/passwd", datetime(2026, 12, 28, 14, 0))
    page = path.read_text()
    assert path.parent == tmp_path
    assert "<script>" not in page
    assert "<img" not in page
    assert 'href="javascript' not in page
    assert "<title>題</title>" in page


def request(env, monkeypatch, tmp_path):
    monkeypatch.setattr(bot, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(bot, "STATE_DIR", tmp_path / "state")
    env.llm.content = "# 猫\n本文"
    env.slack.replies = [{"ts": "1.0", "user": "U1", "text": "レポート：猫"}]
    bot.respond("C1", "1.0", "1.0", env.say)
    assert len(list(tmp_path.glob("*.html"))) == 1
    return env.slack.of("update")[-1]["markdown_text"]


def test_report_is_saved_and_attached(env, monkeypatch, tmp_path):
    uploads = []
    env.slack.files_upload_v2 = lambda **kw: uploads.append(kw)
    assert "reports/" in request(env, monkeypatch, tmp_path)
    assert uploads[0]["title"] == "猫"


def test_report_survives_a_failed_upload(env, monkeypatch, tmp_path):
    def denied(**kw):
        raise RuntimeError("missing_scope")

    env.slack.files_upload_v2 = denied
    assert "files:write" in request(env, monkeypatch, tmp_path)
