"""Pure helpers that turn a Slack thread into chat messages (no Slack/LLM I/O)."""

import re
from dataclasses import dataclass

PLACEHOLDER = "…考え中"
# Marks a reply that is still being generated; such messages are not history.
STREAMING_SUFFIX = "\n\n…(生成中)"


_TRUNCATED_RE = re.compile(r"\s*_?\(生成上限に達したため、ここで打ち切られました\)_?")


@dataclass
class Thread:
    messages: list[dict]  # chat messages incl. system prompt
    bot_participated: bool
    latest_user_ts: str | None  # ts of the newest user message kept in `messages`

    @property
    def ends_with_user(self) -> bool:
        return self.messages[-1]["role"] == "user"


def _strip_boilerplate(text: str) -> str:
    """Drop the bot's own notices so the model does not see them as things it said."""
    if text.startswith((":warning:", "⚠", "(空の応答)")):
        return ""
    return _TRUNCATED_RE.sub("", text).strip()


def build_thread(slack_messages: list[dict], me: str, system_prompt: str) -> Thread:
    msgs: list[dict] = [{"role": "system", "content": system_prompt}]
    participated, latest_user_ts = False, None
    for m in slack_messages:
        text = re.sub(rf"<@{me}>\s*", "", m.get("text", "")).strip()
        if m.get("user") == me and text.endswith(STREAMING_SUFFIX.strip()):
            continue
        if m.get("user") == me:
            text = _strip_boilerplate(text)
        if not text or text == PLACEHOLDER:
            continue
        if m.get("user") == me:
            participated = True
            msgs.append({"role": "assistant", "content": text})
        elif not m.get("bot_id"):
            msgs.append({"role": "user", "content": f"<@{m['user']}>: {text}"})
            latest_user_ts = m["ts"]
    return Thread(msgs, participated, latest_user_ts)


def should_reply(thread: Thread, event_ts: str) -> bool:
    """Reply only to the newest user message, and only if there is something to answer."""
    if not thread.ends_with_user:
        return False
    return thread.latest_user_ts is None or float(event_ts) >= float(thread.latest_user_ts)


def split_message(text: str, limit: int = 3000) -> list[str]:
    """Split text into chunks of at most `limit` chars, preferring paragraph/line breaks.

    A ``` code fence left open at a cut is closed there and reopened in the next chunk.
    """
    chunks: list[str] = []
    rest, reopen = text.strip(), False
    while rest:
        prefix = "```\n" if reopen else ""
        room = limit - len(prefix) - 4  # reserve space for a closing fence
        if len(prefix) + len(rest) <= limit:
            chunks.append(prefix + rest)
            break
        window = rest[:room]
        cut = max(window.rfind("\n\n"), window.rfind("\n"), window.rfind(" "))
        if cut < room // 2:
            cut = room
        head, rest = rest[:cut].rstrip(), rest[cut:].lstrip()
        reopen = (prefix + head).count("```") % 2 == 1
        chunks.append(prefix + head + ("\n```" if reopen else ""))
    return chunks


TRUNCATED_NOTE = "\n\n_(生成上限に達したため、ここで打ち切られました)_"
EMPTY_TRUNCATED = (
    ":warning: 推論中に生成上限に達したため、回答を出力できませんでした。"
    "質問を短く分けるか、`MAX_TOKENS` / `LLAMA_REASONING_BUDGET` を見直してください。"
)


def finalize_reply(content: str | None, finish_reason: str | None) -> str:
    """Turn the raw completion into Slack text, making truncation visible."""
    text = (content or "").strip()
    if finish_reason == "length":
        return text + TRUNCATED_NOTE if text else EMPTY_TRUNCATED
    return text or "(空の応答)"
