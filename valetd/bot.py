"""Slack Socket Mode bot that talks to a local llama.cpp server."""

import logging
import os
import sys
import time

from dotenv import load_dotenv
from openai import OpenAI
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from valetd.history import Thread, build_thread, finalize_reply, should_reply, split_message
from valetd.kanji import to_japanese

load_dotenv()
log = logging.getLogger("valetd")

MODEL = os.getenv("LLAMA_MODEL", "qwen4")
SYSTEM_PROMPT = os.getenv("SYSTEM_PROMPT", "You are a helpful assistant.")
MAX_HISTORY = int(os.getenv("MAX_HISTORY", "30"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "8192"))
LOG_CONTENT = os.getenv("LOG_CONTENT") == "1"
FIX_SIMPLIFIED = os.getenv("FIX_SIMPLIFIED", "1") != "0"
LANGUAGE_GUARD = os.getenv(
    "LANGUAGE_GUARD",
    "日本語で答えるときは日本語の漢字（常用漢字）だけを使い、"
    "中国語の簡体字・繁体字を混ぜないでください。",
)
SYSTEM_PROMPT = f"{SYSTEM_PROMPT}\n{LANGUAGE_GUARD}" if LANGUAGE_GUARD else SYSTEM_PROMPT

# Sampling (llama.cpp's own defaults otherwise; Qwen drifts into Chinese at temperature 1.0).
SAMPLING = {
    "temperature": float(os.getenv("TEMPERATURE", "0.7")),
    "top_p": float(os.getenv("TOP_P", "0.8")),
    "presence_penalty": float(os.getenv("PRESENCE_PENALTY", "0")),
}
EXTRA_SAMPLING = {
    "top_k": int(os.getenv("TOP_K", "20")),
    "min_p": float(os.getenv("MIN_P", "0")),
}

llm = OpenAI(base_url=os.getenv("LLAMA_BASE_URL", "http://127.0.0.1:8080/v1"), api_key="none")
app = App(token=os.environ["SLACK_BOT_TOKEN"])

_bot_user_id: str | None = None


def bot_id() -> str:
    global _bot_user_id
    if _bot_user_id is None:
        _bot_user_id = app.client.auth_test()["user_id"]
    return _bot_user_id


def fetch_thread(channel: str, thread_ts: str) -> Thread:
    replies = app.client.conversations_replies(channel=channel, ts=thread_ts, limit=MAX_HISTORY)
    return build_thread(replies["messages"][-MAX_HISTORY:], bot_id(), SYSTEM_PROMPT)


def respond(channel: str, thread_ts: str, event_ts: str, say, thread: Thread | None = None):
    thread = thread or fetch_thread(channel, thread_ts)
    if not should_reply(thread, event_ts):
        log.info(
            "skip channel=%s thread=%s event_ts=%s (stale or nothing to answer)",
            channel,
            thread_ts,
            event_ts,
        )
        return
    messages = thread.messages
    placeholder = say(text="…考え中", thread_ts=thread_ts)
    started = time.perf_counter()
    try:
        out = llm.chat.completions.create(
            model=MODEL,
            messages=messages,
            max_tokens=MAX_TOKENS,
            extra_body=EXTRA_SAMPLING,
            **SAMPLING,
        )
        choice = out.choices[0]
        reply = finalize_reply(choice.message.content, choice.finish_reason)
        fixed = 0
        if FIX_SIMPLIFIED:
            reply, fixed = to_japanese(reply)
        usage = out.usage
        log.info(
            "replied channel=%s thread=%s elapsed=%.1fs prompt_tokens=%s completion_tokens=%s "
            "finish=%s simplified_fixed=%d",
            channel,
            thread_ts,
            time.perf_counter() - started,
            usage.prompt_tokens if usage else "?",
            usage.completion_tokens if usage else "?",
            choice.finish_reason,
            fixed,
        )
        if LOG_CONTENT:
            log.info("content in=%r out=%r", messages[-1]["content"], reply)
    except Exception as e:
        log.exception("llm failed channel=%s thread=%s", channel, thread_ts)
        reply = f":warning: LLM呼び出しに失敗しました: `{e}`"
    post_reply(channel, thread_ts, placeholder["ts"], reply)


def post_reply(channel: str, thread_ts: str, placeholder_ts: str, reply: str):
    """Replace the placeholder with the first chunk and post the rest in the same thread."""
    first, *rest = split_message(reply)
    try:
        app.client.chat_update(channel=channel, ts=placeholder_ts, text=first)
        for chunk in rest:
            app.client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=chunk)
    except Exception as e:
        log.exception("slack post failed channel=%s thread=%s", channel, thread_ts)
        app.client.chat_update(
            channel=channel,
            ts=placeholder_ts,
            text=f":warning: Slackへの送信に失敗しました: `{e}`",
        )


@app.event("app_mention")
def on_mention(event, say):
    log.info("event=app_mention channel=%s user=%s", event["channel"], event.get("user"))
    respond(event["channel"], event.get("thread_ts") or event["ts"], event["ts"], say)


@app.event("message")
def on_message(event, say):
    if event.get("subtype") or event.get("bot_id") or event.get("user") == bot_id():
        return
    channel, text = event["channel"], event.get("text", "")
    if f"<@{bot_id()}>" in text:
        return  # handled by app_mention
    if event.get("channel_type") == "im":
        log.info("event=dm channel=%s user=%s", channel, event.get("user"))
        respond(channel, event.get("thread_ts") or event["ts"], event["ts"], say)
        return
    # In channels: follow up only in threads where the bot already replied.
    thread_ts = event.get("thread_ts")
    if not thread_ts:
        return
    thread = fetch_thread(channel, thread_ts)
    if thread.bot_participated:
        log.info(
            "event=thread_followup channel=%s thread=%s user=%s",
            channel,
            thread_ts,
            event.get("user"),
        )
        respond(channel, thread_ts, event["ts"], say, thread)


def watch_connection(handler: SocketModeHandler, interval: float = 30.0, max_down: int = 4):
    """Exit when the socket stays down so the supervisor (launchd) restarts us.

    The SDK's own reconnect sometimes never recovers after sleep / network loss.
    """
    down = 0
    while True:
        time.sleep(interval)
        if handler.client.is_connected():
            down = 0
            continue
        down += 1
        log.warning("socket disconnected (%d/%d)", down, max_down)
        if down >= max_down:
            log.error("socket did not recover; exiting for restart")
            sys.exit(1)


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    handler = SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"])
    handler.connect()
    log.info("connected to Slack Socket Mode as %s (model=%s)", bot_id(), MODEL)
    watch_connection(handler)


if __name__ == "__main__":
    main()
