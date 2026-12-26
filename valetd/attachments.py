"""Inline attached text files into Slack messages before they become chat history."""

import logging
import urllib.request
from collections.abc import Callable
from urllib.parse import urlparse

log = logging.getLogger("valetd")

MARKER = "[添付ファイル: "
MAX_FILE_BYTES = 200_000
MAX_TOTAL_CHARS = 12_000  # across the whole thread, so the context window is not exhausted
TEXT_TYPES = {"application/json", "application/xml", "application/x-yaml", "application/x-sh"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # never forward the bot token to another URL


def download(url: str, token: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "files.slack.com":
        raise ValueError("unexpected file host")
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})  # noqa: S310
    with urllib.request.build_opener(_NoRedirect).open(request, timeout=20) as response:
        # Without the files:read scope Slack answers with its HTML sign-in page.
        if response.headers.get_content_type() == "text/html":
            raise PermissionError("got HTML instead of the file (is files:read granted?)")
        return response.read(MAX_FILE_BYTES + 1).decode("utf-8")


def _is_text(file: dict) -> bool:
    mimetype = file.get("mimetype", "")
    return mimetype.startswith("text/") or mimetype in TEXT_TYPES


def inline_files(messages: list[dict], fetch: Callable[[str], str]) -> list[dict]:
    """Return messages with users' text files appended to their text, newest files first."""
    budget, out = MAX_TOTAL_CHARS, []
    for message in reversed(messages):
        text = message.get("text", "")
        for file in [] if message.get("bot_id") else message.get("files", []):
            name = file.get("name", "file")
            if not _is_text(file):
                body = "(テキスト以外のため読めません)"
            elif file.get("size", 0) > MAX_FILE_BYTES:
                body = "(大きすぎるため読めません)"
            elif budget <= 0:
                body = "(文脈の上限のため省略)"
            else:
                try:
                    content = fetch(file["url_private_download"])
                    body = content[:budget] + ("\n(以下省略)" if len(content) > budget else "")
                    budget -= len(content[:budget])
                except Exception as e:  # one unreadable file must not block the reply
                    log.warning("attachment unreadable id=%s: %s", file.get("id"), type(e).__name__)
                    body = "(読み込めませんでした)"
            text += f"\n\n{MARKER}{name}]\n{body}\n[添付ここまで]"
        out.append({**message, "text": text})
    return out[::-1]
