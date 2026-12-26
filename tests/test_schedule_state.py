from datetime import datetime, time

from valetd.scheduler import JST, Planner


def at(h, m=0, d=26):
    return datetime(2026, 12, d, h, m, tzinfo=JST)


def test_restart_keeps_plan_and_never_repeats_a_slot(tmp_path):
    path = tmp_path / "state" / "schedule.json"
    first = Planner(time(8), 2, (10, 21), state_path=path)
    assert first.due(at(8)) == ["morning"]
    second = Planner(time(8), 2, (10, 21), state_path=path)
    assert second.restore(at(8, 1))
    assert second.pending == first.pending
    assert second.due(at(8, 1)) == []


def test_stale_changed_or_broken_state_is_ignored(tmp_path):
    path = tmp_path / "schedule.json"
    assert not Planner(time(8), 2, (10, 21), state_path=path).restore(at(8))
    Planner(time(8), 2, (10, 21), state_path=path).due(at(7))
    assert not Planner(time(8), 3, (10, 21), state_path=path).restore(at(8))
    assert not Planner(time(8), 2, (10, 21), state_path=path).restore(at(8, d=27))
    path.write_text("{broken")
    assert not Planner(time(8), 2, (10, 21), state_path=path).restore(at(8))
