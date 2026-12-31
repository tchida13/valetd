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

# Dracula colours on screen; printing switches to a white page.
_STYLE = """
:root { --bg:#282a36; --bar:#21222c; --fg:#f8f8f2; --soft:#343746; --stripe:#2f3140;
  --line:#44475a; --muted:#9aa5ce; --cyan:#8be9fd; --green:#50fa7b; --orange:#ffb86c;
  --pink:#ff79c6; --purple:#bd93f9; --yellow:#f1fa8c; --quote:#f1fa8c; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); line-height: 1.85;
  overflow-wrap: anywhere; font-family: -apple-system, "Hiragino Sans", sans-serif; }
header { background: var(--bar); border-bottom: 3px solid var(--purple);
  padding: 2.6rem 0 2.2rem; margin-bottom: 1.8rem; }
header div, main, footer { max-width: 46rem; margin: 0 auto; padding: 0 1.2rem; }
h1 { margin: 0; font-size: 1.8rem; line-height: 1.4; color: var(--pink); }
header p { margin: .4rem 0 0; font-size: .9rem; color: var(--muted); }
a { color: var(--cyan); }
nav { background: var(--bar); border: 1px solid var(--line); border-radius: 8px;
  padding: .6rem 1.2rem; }
nav ul { display: flex; flex-wrap: wrap; gap: .2rem 2rem; margin: 0; padding-left: 1.2rem; }
li::marker { color: var(--green); }
h2 { font-size: 1.2rem; line-height: 1.4; margin: 2.2rem 0 .6rem; padding-left: .7rem;
  border-left: 5px solid var(--pink); color: var(--purple); }
h3 { font-size: 1.05rem; color: var(--cyan); }
strong { color: var(--orange); }
.summary { background: var(--soft); border: 1px solid var(--purple); border-radius: 10px;
  padding: .2rem 1.3rem; margin-top: 1.6rem; }
.summary h2 { margin-top: 1rem; border: 0; padding: 0; color: var(--green); }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; }
th, td { padding: .45rem .8rem; text-align: left; border-bottom: 1px solid var(--line); }
th { background: var(--line); color: var(--cyan); }
tbody tr:nth-child(even) { background: var(--stripe); }
blockquote { margin: 1.2rem 0; padding: .2rem 1rem; border-left: 4px solid var(--yellow);
  border-radius: 0 6px 6px 0; background: var(--soft); color: var(--quote); }
code { color: var(--green); }
pre { background: var(--bar); padding: 1rem; overflow-x: auto; border-radius: 8px; }
footer { margin-top: 3rem; padding-bottom: 2rem; font-size: .85rem; color: var(--muted); }
@media print {
  :root { --bg:#fff; --bar:#fff; --fg:#222; --soft:#f3f1fb; --stripe:#f3f1fb; --line:#d6d3e6;
    --muted:#555; --cyan:#036a96; --green:#14710a; --orange:#a34d14; --pink:#a3144d;
    --purple:#644ac9; --yellow:#846e15; --quote:#222; }
  * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  tr, blockquote { break-inside: avoid; }
  h2 { break-after: avoid; }
}
"""

_PAGE = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{style}</style>
</head>
<body>
<header><div><h1>{title}</h1><p>{created} ・ valetd</p></div></header>
<main>
{body}</main>
<footer>{created} に valetd が作成しました。内容は確認してから使ってください。</footer>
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


def _render_body(markdown: str) -> str:
    """The text under the title, one section per "##" heading, with a table of contents."""
    env: dict = {}
    tokens = _MARKDOWN.parse(markdown, env)

    # The title is shown in the page header, so drop it from the body.
    for i, token in enumerate(tokens):
        if token.type == "heading_open" and token.tag == "h1" and token.level == 0:
            del tokens[i : i + 3]
            break

    starts = [
        i
        for i, t in enumerate(tokens)
        if t.type == "heading_open" and t.tag == "h2" and t.level == 0
    ]

    def render(part: list) -> str:
        return _MARKDOWN.renderer.render(part, _MARKDOWN.options, env)

    if not starts:
        return render(tokens)

    links, sections = [], []
    for number, (start, end) in enumerate(zip(starts, [*starts[1:], len(tokens)], strict=True), 1):
        heading = "".join(
            child.content
            for child in tokens[start + 1].children or []
            if child.type in ("text", "code_inline")
        )
        links.append(f'<li><a href="#s{number}">{html.escape(heading)}</a></li>')
        kind = ' class="summary"' if "要約" in heading else ""
        sections.append(f'<section id="s{number}"{kind}>\n{render(tokens[start:end])}</section>\n')
    contents = f"<nav><ul>{''.join(links)}</ul></nav>\n"
    return render(tokens[: starts[0]]) + contents + "".join(sections)


def save(directory: Path, markdown: str, topic: str, now: datetime) -> Path:
    page = _PAGE.format(
        title=html.escape(title_of(markdown, topic)),
        style=_STYLE,
        body=_render_body(markdown),
        created=now.strftime("%Y-%m-%d %H:%M"),
    )
    # Only word characters survive, so the topic cannot escape the directory.
    slug = re.sub(r"[^\w-]+", "_", topic).strip("_")[:40] or "report"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{now:%Y%m%d-%H%M%S}-{slug}.html"
    path.write_text(page, encoding="utf-8")
    return path
