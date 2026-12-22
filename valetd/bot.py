"""Slack Socket Mode bot that talks to a local llama.cpp server."""

import logging
import os
import re

from dotenv import load_dotenv
from openai import OpenAI
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

load_dotenv()
log = logging.getLogger("valetd")

MODEL = os.getenv("LLAMA_MODEL", "qwen4")
SYSTEM_PROMPT = os.getenv("SYSTEM_PROMPT", "You are a helpful assistant.")
MAX_HISTORY = int(os.getenv("MAX_HISTORY", "30"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "8192"))

llm = OpenAI(base_url=os.getenv("LLAMA_BASE_URL", "http://127.0.0.1:8080/v1"), api_key="none")
app = App(token=os.environ["SLACK_BOT_TOKEN"])

_bot_user_id: str | None = None


def bot_id() -> str:
    global _bot_user_id
    if _bot_user_id is None:
        _bot_user_id = app.client.auth_test()["user_id"]
    return _bot_user_id


def build_messages(channel: str, thread_ts: str) -> tuple[list[dict], bool]:
    """Return (chat messages, whether the bot already took part in the thread)."""
    me = bot_id()
    replies = app.client.conversations_replies(channel=channel, ts=thread_ts, limit=MAX_HISTORY)
    msgs, bot_participated = [{"role": "system", "content": SYSTEM_PROMPT}], False
    for m in replies["messages"][-MAX_HISTORY:]:
        text = re.sub(rf"<@{me}>\s*", "", m.get("text", "")).strip()
        if not text:
            continue
        if m.get("user") == me:
            bot_participated = True
            msgs.append({"role": "assistant", "content": text})
        elif not m.get("bot_id"):
            msgs.append({"role": "user", "content": f"<@{m['user']}>: {text}"})
    return msgs, bot_participated


def respond(channel: str, thread_ts: str, say, messages: list[dict] | None = None):
    if messages is None:
        messages, _ = build_messages(channel, thread_ts)
    placeholder = say(text="…考え中", thread_ts=thread_ts)
    try:
        out = llm.chat.completions.create(model=MODEL, messages=messages, max_tokens=MAX_TOKENS)
        reply = (out.choices[0].message.content or "").strip() or "(空の応答)"
    except Exception as e:
        log.exception("llm failed")
        reply = f":warning: LLM呼び出しに失敗しました: `{e}`"
    app.client.chat_update(channel=channel, ts=placeholder["ts"], text=reply)


@app.event("app_mention")
def on_mention(event, say):
    respond(event["channel"], event.get("thread_ts") or event["ts"], say)


@app.event("message")
def on_message(event, say):
    if event.get("subtype") or event.get("bot_id") or event.get("user") == bot_id():
        return
    channel, text = event["channel"], event.get("text", "")
    if f"<@{bot_id()}>" in text:
        return  # handled by app_mention
    if event.get("channel_type") == "im":
        respond(channel, event.get("thread_ts") or event["ts"], say)
        return
    # In channels: follow up only in threads where the bot already replied.
    thread_ts = event.get("thread_ts")
    if not thread_ts:
        return
    messages, participated = build_messages(channel, thread_ts)
    if participated:
        respond(channel, thread_ts, say, messages)


def main():
    logging.basicConfig(level=logging.INFO)
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()


if __name__ == "__main__":
    main()
