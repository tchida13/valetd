import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "rotate_logs.sh"


def test_rotates_only_large_logs_and_caps_generations(tmp_path):
    (tmp_path / "small.log").write_text("x")
    for i in range(5):
        (tmp_path / "bot.log").write_text(f"{i}" * 20)
        env = {**os.environ, "LOG_MAX_BYTES": "10", "LOG_KEEP": "2"}
        subprocess.run([str(SCRIPT), str(tmp_path)], check=True, env=env)  # noqa: S603
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "bot.log",
        "bot.log.1",
        "bot.log.2",
        "small.log",
    ]
    assert (tmp_path / "bot.log").read_text() == ""
    assert (tmp_path / "bot.log.1").read_text() == "4" * 20
