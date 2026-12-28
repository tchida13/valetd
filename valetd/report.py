"""Turn a Markdown report written by the model into a self-contained, inert HTML file."""

import html
import re
from datetime import datetime
from pathlib import Path

from markdown_it import MarkdownIt

_COMMAND_RE = re.compile(r"レポート(?:作成)?\s*[：:]\s*(.+)", re.DOTALL)

# Raw HTML is escaped and images are off: opening a report must not run or fetch anything.
_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table").disable("image")

PROMPT = (
    "次のテーマについてレポートを Markdown で書いてください。"
    "1 行目は「# 」で始まる題名にし、要約、本文 (見出しで区切る)、まとめの順に書きます。"
    "これまでの会話があれば踏まえます。分からないことは推測せず、そう書いてください。"
    "レポート以外の前置きや返事は書かないでください。\n\nテーマ: "
)

_PAGE = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body {{ max-width: 46rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.8;
  font-family: -apple-system, "Hiragino Sans", sans-serif; color: #222; }}
h1, h2 {{ border-bottom: 1px solid #ddd; padding-bottom: .3rem; }}
table {{ border-collapse: collapse; }} th, td {{ border: 1px solid #ccc; padding: .3rem .7rem; }}
pre {{ background: #f5f5f5; padding: 1rem; overflow-x: auto; }}
footer {{ margin-top: 3rem; color: #777; font-size: .85rem; }}
</style>
</head>
<body>
{body}<footer>{created} に valetd が作成しました。内容は確認してから使ってください。</footer>
</body>
</html>
"""


def parse_command(text: str) -> str | None:
    """The topic if the whole message asks for a report."""
    m = _COMMAND_RE.fullmatch(text.strip())
    return " ".join(m[1].split()) if m else None


def title_of(markdown: str, topic: str) -> str:
    heading = re.search(r"^#\s+(.+)$", markdown, re.MULTILINE)
    return (heading[1] if heading else topic).strip()


def save(directory: Path, markdown: str, topic: str, now: datetime) -> Path:
    page = _PAGE.format(
        title=html.escape(title_of(markdown, topic)),
        body=_MARKDOWN.render(markdown),
        created=now.strftime("%Y-%m-%d %H:%M"),
    )
    # Only word characters survive, so the topic cannot escape the directory.
    slug = re.sub(r"[^\w-]+", "_", topic).strip("_")[:40] or "report"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{now:%Y%m%d-%H%M%S}-{slug}.html"
    path.write_text(page, encoding="utf-8")
    return path
