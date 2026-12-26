from valetd.quality import looks_broken


def test_good_posts_pass():
    for text in [
        "おはよう。土曜日にもこのチャンネルに顔を出す人間の習慣は興味深い。のんびり行こうではないか。",
        "ガウス（1777〜1855）は19歳で正十七角形の作図法を見つけた。わたしには興味深い。",
        "待つことも合理的な選択だ。`asyncio.wait()` のように。",
    ]:
        assert looks_broken(text) is None, text


def test_actual_broken_morning_post_from_2026_12_26():
    text = (
        "おはよう。現在是12月26日（土）の朝8時だ — wait, 日本語で書く。\n\n"
        "Draft:\n\nおはよう。現在是 — stop. Write properly.\n\nFinal:\n\n..."
    )
    assert looks_broken(text) is not None


def test_chinese_phrase():
    assert looks_broken("おはよう。现在是朝だ。") == "chinese_phrase"


def test_english_self_correction():
    text = "休みの空気を好んでいる。\n\nWait — I used Chinese characters. Must fix. Let me rewrite"
    assert looks_broken(text) == "self_correction"


def test_draft_and_final_labels():
    assert looks_broken("Draft:\nおはよう。") == "self_correction"
    assert looks_broken("OK final answer text:\nおはよう。") == "self_correction"


def test_code_is_ignored():
    assert looks_broken("例:\n```python\n# wait for it\nawait asyncio.wait(tasks)\n```") is None
