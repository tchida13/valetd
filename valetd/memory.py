"""Facts users ask the bot to remember, kept in a local file or a Notion page."""

import json
import re
import threading
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_TEXT = 500  # one memory
MAX_PROMPT_CHARS = 3000  # all of one user's memories in the system prompt

_REMEMBER_RE = re.compile(r"(?:覚えて|おぼえて)\s*[：:]\s*(.+)", re.DOTALL)
_FORGET_RE = re.compile(r"忘れて\s*[：:]\s*(.+)", re.DOTALL)
_LIST_RE = re.compile(r"記憶一覧[。\s]*")


@dataclass
class Entry:
    id: str
    user: str  # Slack user ID; empty means everyone (e.g. typed into Notion by hand)
    text: str


class LocalMemory:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def load(self) -> list[Entry]:
        try:
            return [Entry(**e) for e in json.loads(self.path.read_text())]
        except FileNotFoundError:
            return []

    def _save(self, entries: list[Entry]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(e) for e in entries], ensure_ascii=False))
        tmp.replace(self.path)

    def add(self, user: str, text: str):
        with self._lock:
            self._save([*self.load(), Entry(uuid.uuid4().hex, user, text)])

    def remove(self, entry_id: str):
        with self._lock:
            self._save([e for e in self.load() if e.id != entry_id])


class NotionMemory:
    """One bulleted list item per memory: "[U123] text". The page can be edited by hand."""

    API = "https://api.notion.com/v1/blocks/"
    VERSION = "2026-03-11"
    _LINE_RE = re.compile(r"\[(\w+)\]\s*(.*)", re.DOTALL)

    def __init__(self, token: str, page_id: str):
        self.token, self.page_id = token, page_id

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        request = urllib.request.Request(  # noqa: S310 (fixed https host)
            self.API + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Notion-Version": self.VERSION,
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return json.load(response)

    def load(self) -> list[Entry]:
        entries, cursor = [], None
        while True:
            query = {"page_size": 100, **({"start_cursor": cursor} if cursor else {})}
            page = self._call("GET", f"{self.page_id}/children?{urllib.parse.urlencode(query)}")
            for block in page["results"]:
                if block.get("type") != "bulleted_list_item":
                    continue
                parts = block["bulleted_list_item"]["rich_text"]
                line = "".join(p.get("plain_text", "") for p in parts).strip()
                match = self._LINE_RE.fullmatch(line)
                user, text = match.groups() if match else ("", line)
                if text:
                    entries.append(Entry(block["id"], user, text))
            if not page.get("has_more"):
                return entries
            cursor = page["next_cursor"]

    def add(self, user: str, text: str):
        rich_text = [{"type": "text", "text": {"content": f"[{user}] {text}"}}]
        block = {"type": "bulleted_list_item", "bulleted_list_item": {"rich_text": rich_text}}
        self._call("PATCH", f"{self.page_id}/children", {"children": [block]})

    def remove(self, entry_id: str):
        self._call("DELETE", entry_id)  # moves the block to Notion's trash


def parse_command(text: str) -> tuple[str, str] | None:
    """("remember" | "forget" | "list", argument) if the whole message is a memory command."""
    text = text.strip()
    if m := _REMEMBER_RE.fullmatch(text):
        return "remember", " ".join(m[1].split())
    if m := _FORGET_RE.fullmatch(text):
        return "forget", " ".join(m[1].split())
    if _LIST_RE.fullmatch(text):
        return "list", ""
    return None


def run_command(store, user: str, command: str, argument: str) -> str:
    """Apply a command to the user's own memories and describe the result."""
    if command == "remember":
        if len(argument) > MAX_TEXT:
            return f"長すぎます。{MAX_TEXT} 文字以内にしてください。"
        store.add(user, argument)
        return f"覚えました: {argument}"
    mine = [e for e in store.load() if e.user in (user, "")]
    if command == "list":
        if not mine:
            return "まだ何も覚えていません。"
        return "覚えていること:\n" + "\n".join(f"- {e.text}" for e in mine)
    matched = [e for e in mine if argument in e.text]
    for entry in matched:
        store.remove(entry.id)
    if not matched:
        return "該当する記憶はありません。"
    return "忘れました:\n" + "\n".join(f"- {e.text}" for e in matched)


def prompt_section(entries: list[Entry], user: str) -> str:
    """System prompt addition with this user's memories, newest kept when over budget."""
    lines, size = [], 0
    for entry in reversed([e for e in entries if e.user in (user, "")]):
        size += len(entry.text)
        if size > MAX_PROMPT_CHARS:
            break
        lines.append(f"- {entry.text}")
    if not lines:
        return ""
    return (
        "\n\n以下はこのユーザーが覚えてほしいと伝えた情報です。必要なときに参考にしてください。\n"
        + ("\n".join(reversed(lines)))
    )
