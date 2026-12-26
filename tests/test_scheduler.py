import random
from datetime import date, datetime, time

import pytest

from valetd.scheduler import (
    JST,
    TOPICS,
    Planner,
    parse_hhmm,
    parse_window,
    plan_day,
    prompt_for,
)


def at(h, m=0, d=26):
    return datetime(2026, 12, d, h, m, tzinfo=JST)


def test_parse():
    assert parse_hhmm("08:00") == time(8, 0)
    assert parse_window("10-21") == (10, 21)
    with pytest.raises(ValueError):
        parse_window("21-10")


def test_plan_day_has_morning_and_random_slots_in_window():
    slots = plan_day(date(2026, 12, 26), time(8), 3, (10, 21), random.Random(0))
    assert slots[0].kind == "morning" and slots[0].at == at(8)
    trivia = [s for s in slots if s.kind == "trivia"]
    assert len(trivia) == 3
    assert all(at(10) <= s.at < at(21) for s in trivia)
    assert slots == sorted(slots, key=lambda s: s.at)


def test_planner_posts_each_slot_once():
    p = Planner(time(8), 0, (10, 21))
    assert p.due(at(7, 59)) == []
    assert p.due(at(8, 0)) == ["morning"]
    assert p.due(at(8, 1)) == []


def test_planner_skips_slots_missed_beyond_grace():
    # Started (or woke from sleep) long after 08:00: do not post a stale greeting.
    p = Planner(time(8), 0, (10, 21))
    assert p.due(at(9, 0)) == []
    assert [s.kind for s in p.skipped] == ["morning"]


def test_planner_replans_next_day():
    p = Planner(time(8), 0, (10, 21))
    p.due(at(8, 0))
    assert p.due(at(8, 0, d=27)) == ["morning"]


def test_prompts():
    morning = prompt_for("morning", at(8), random.Random(0))
    assert "土曜日" in morning
    assert "12月26日" not in morning  # stating the date triggers "现在是" drift (#21)
    trivia = prompt_for("trivia", at(12), random.Random(0))
    assert any(t in trivia for t in TOPICS)
