"""Daily schedule for proactive posts: a morning greeting and random trivia (no Slack/LLM I/O)."""

import json
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
# A slot missed by more than this (e.g. the Mac was asleep) is skipped, not posted late.
GRACE = timedelta(minutes=10)

WEEKDAYS = "月火水木金土日"
TOPICS = [
    "哲学",
    "物理学",
    "数学",
    "化学",
    "生物学",
    "天文学",
    "医学",
    "心理学",
    "計算機科学",
    "発明・技術史",
]

MORNING_PROMPT = (
    "Slackチャンネルの皆に向けて、朝の挨拶を投稿してください。参考までに、今日は{weekday}曜日。"
    "2〜4文で、見出しや箇条書きは使わない。日付や時刻は書かない。"
    "調査・統計・研究結果などの根拠を示せない話は持ち出さない。"
)
TRIVIA_PROMPT = (
    "{topic}の分野の偉人をひとり選び、広く知られた確かな事実に基づく豆知識を1つ、"
    "Slackへの呟きとして投稿してください。人物名と年代を含め、3〜5文で、最後に短い感想を添える。"
    "不確かな逸話や数値は書かない。見出しや箇条書き、「（感想）」のようなラベルは使わず、"
    "感想は本文の最後の一文として自然に書く。"
)


@dataclass(frozen=True)
class Slot:
    at: datetime
    kind: str  # "morning" | "trivia"


def parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def parse_window(value: str) -> tuple[int, int]:
    start, end = (int(v) for v in value.split("-"))
    if not 0 <= start < end <= 24:
        raise ValueError(f"invalid window: {value}")
    return start, end


def plan_day(
    day: date, morning: time, n_random: int, window: tuple[int, int], rng: random.Random
) -> list[Slot]:
    slots = [Slot(datetime.combine(day, morning, JST), "morning")]
    start = datetime.combine(day, time(window[0]), JST)
    minutes = (window[1] - window[0]) * 60
    for offset in rng.sample(range(minutes), min(n_random, minutes)):
        slots.append(Slot(start + timedelta(minutes=offset), "trivia"))
    return sorted(slots, key=lambda s: s.at)


class Planner:
    """Yields the kinds of posts that are due; replans at each new day."""

    def __init__(
        self,
        morning: time,
        n_random: int,
        window: tuple[int, int],
        rng: random.Random | None = None,
        state_path: Path | None = None,
    ):
        self.morning, self.n_random, self.window = morning, n_random, window
        self.rng = rng or random.Random()
        self.day: date | None = None
        self.pending: list[Slot] = []
        self.skipped: list[Slot] = []
        self.state_path = state_path

    def _settings(self) -> str:
        return f"{self.morning}/{self.n_random}/{self.window}"

    def restore(self, now: datetime) -> bool:
        """Reload today's remaining slots, unless the settings changed since they were saved."""
        if self.state_path is None:
            return False
        try:
            state = json.loads(self.state_path.read_text())
            if (state["day"], state["settings"]) != (now.date().isoformat(), self._settings()):
                return False
            pending = [Slot(datetime.fromisoformat(at), kind) for at, kind in state["pending"]]
        except (OSError, ValueError, KeyError, TypeError):
            return False
        self.day, self.pending = now.date(), pending
        return True

    def _save(self) -> None:
        if self.state_path is None:
            return
        state = {
            "day": self.day.isoformat(),
            "settings": self._settings(),
            "pending": [(s.at.isoformat(), s.kind) for s in self.pending],
        }
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(self.state_path)

    def due(self, now: datetime) -> list[str]:
        changed = self.day != now.date()
        if changed:
            self.day = now.date()
            self.pending = plan_day(self.day, self.morning, self.n_random, self.window, self.rng)
        kinds = []
        while self.pending and self.pending[0].at <= now:
            slot = self.pending.pop(0)
            if now - slot.at <= GRACE:
                kinds.append(slot.kind)
            else:
                self.skipped.append(slot)
            changed = True
        # Saved before posting, so a restart never posts the same slot twice.
        if changed:
            self._save()
        return kinds


def prompt_for(kind: str, now: datetime, rng: random.Random) -> str:
    if kind == "morning":
        return MORNING_PROMPT.format(
            date=f"{now.month}月{now.day}日", weekday=WEEKDAYS[now.weekday()]
        )
    return TRIVIA_PROMPT.format(topic=rng.choice(TOPICS))
