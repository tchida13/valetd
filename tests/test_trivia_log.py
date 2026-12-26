from valetd import bot, trivia_log


def test_record_caps_and_moves_repeats_to_the_end(tmp_path):
    path = tmp_path / "state" / "people.json"
    for name in [*map(str, range(40)), "20"]:
        trivia_log.record(path, name)
    names = trivia_log.load(path)
    assert len(names) == 30
    assert names[-1] == "20"


def test_recent_people_are_excluded_and_new_one_is_recorded(env, monkeypatch, tmp_path):
    monkeypatch.setattr(bot, "STATE_DIR", tmp_path)
    trivia_log.record(bot.trivia_path(), "ガウス")
    env.llm.content = "ガウスは数学者だ。"
    assert bot.generate_post("trivia", attempts=2) is None
    assert "ガウス" in env.llm.requests[0]["messages"][-1]["content"]
    env.llm.content = "オイラー"
    bot.remember_person("オイラーは数学者だ。")
    assert trivia_log.load(bot.trivia_path()) == ["ガウス", "オイラー"]
