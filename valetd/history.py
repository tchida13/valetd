"""Pure helpers that turn a Slack thread into chat messages (no Slack/LLM I/O)."""

import re
from dataclasses import dataclass

PLACEHOLDER = "…考え中"


@dataclass
class Thread:
    messages: list[dict]  # chat messages incl. system prompt
    bot_participated: bool
    latest_user_ts: str | None  # ts of the newest user message kept in `messages`

    @property
    def ends_with_user(self) -> bool:
        return self.messages[-1]["role"] == "user"


def build_thread(slack_messages: list[dict], me: str, system_prompt: str) -> Thread:
    msgs: list[dict] = [{"role": "system", "content": system_prompt}]
    participated, latest_user_ts = False, None
    for m in slack_messages:
        text = re.sub(rf"<@{me}>\s*", "", m.get("text", "")).strip()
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
