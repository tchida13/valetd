"""Remember which people recent trivia posts were about."""

import json
from pathlib import Path

KEEP = 30


def load(path: Path) -> list[str]:
    try:
        names = json.loads(path.read_text())
    except (OSError, ValueError):
        return []
    return [n for n in names if isinstance(n, str)] if isinstance(names, list) else []


def record(path: Path, name: str) -> None:
    names = [*(n for n in load(path) if n != name), name][-KEEP:]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(names, ensure_ascii=False))
