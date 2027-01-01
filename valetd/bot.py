"""Slack Socket Mode bot that talks to a local llama.cpp server."""

import json
import logging
import os
import random
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from valetd import improve, memory, report, search, trivia_log
from valetd.attachments import MARKER, download, inline_files
from valetd.config import Config
from valetd.history import (
    PLACEHOLDER,
    STREAMING_SUFFIX,
    Thread,
    build_thread,
    finalize_reply,
    should_reply,
    split_message,
)
from valetd.kanji import to_japanese
from valetd.quality import looks_broken
from valetd.sanitize import defuse_mentions
from valetd.scheduler import JST, Planner, prompt_for

log = logging.getLogger("valetd")

# Set by setup(); tests replace them with fakes.
cfg = Config()
llm: OpenAI | None = None
app: App | None = None

# Message subtypes that are still a person talking; edits, joins etc. are ignored.
REPLYABLE_SUBTYPES = (None, "file_share", "thread_broadcast")

STATE_DIR = Path(__file__).resolve().parent.parent / "state"
REPORT_DIR = STATE_DIR.parent / "reports"

# Slack accepts 12,000 characters of markdown_text; leave some margin.
MARKDOWN_LIMIT = 11000

# Seconds between preview updates, well within chat.update's rate limit.
STREAM_INTERVAL = 3.0
MAX_SEARCHES = 3
NO_UNFURL = {"unfurl_links": False, "unfurl_media": False}

REGENERATE, DELETE = "repeat", "wastebasket"

_regenerating: set[str] = set()
_regenerating_lock = threading.Lock()
_bot_user_id: str | None = None
_rng = random.Random()


def make_llm(config: Config) -> OpenAI:
    # No retries: retrying a hung server only multiplies the wait.
    return OpenAI(
        base_url=config.base_url, api_key="none", timeout=config.llm_timeout, max_retries=0
    )


def setup() -> None:
    """Load settings and build the Slack and LLM clients."""
    global cfg, llm, app
    load_dotenv()
    cfg = Config.from_env(os.environ)
    llm = make_llm(cfg)
    app = App(token=os.environ["SLACK_BOT_TOKEN"])
    app.event("app_mention")(on_mention)
    app.event("message")(on_message)
    app.event("reaction_added")(on_reaction)


def bot_id() -> str:
    global _bot_user_id
    if _bot_user_id is None:
        _bot_user_id = app.client.auth_test()["user_id"]
    return _bot_user_id


def to_thread(messages: list[dict]) -> Thread:
    messages = inline_files(messages, lambda url: download(url, app.client.token))
    return build_thread(messages, bot_id(), cfg.system_prompt)


def fetch_replies(channel: str, thread_ts: str, latest_ts: str | None = None) -> list[dict]:
    """The thread's parent and newest replies, at most cfg.max_history messages.

    conversations.replies pages from the oldest message, so every page has to be read.
    """
    parent: list[dict] = []
    latest: deque[dict] = deque(maxlen=max(cfg.max_history - 1, 1))
    cursor = None
    while True:
        page = app.client.conversations_replies(
            channel=channel, ts=thread_ts, limit=200, cursor=cursor, latest=latest_ts
        )
        for message in page["messages"]:
            if message.get("ts") == thread_ts:
                parent = [message]
            else:
                latest.append(message)
        cursor = (page.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            return parent + list(latest)


def fetch_thread(channel: str, thread_ts: str) -> Thread:
    return to_thread(fetch_replies(channel, thread_ts))


def fetch_dm(channel: str, event_ts: str) -> Thread:
    """Recent top-level DM messages; anything older than the window is a new conversation."""
    history = app.client.conversations_history(
        channel=channel,
        oldest=str(float(event_ts) - cfg.dm_history_hours * 3600),
        limit=cfg.max_history,
    )
    return to_thread(history["messages"][::-1])


def request_completion(
    messages: list[dict], on_partial: Callable[[str], None] | None, tools: list | None = None
):
    """Return (content, finish_reason, usage, tool_calls).

    Streams when a partial callback is given; tools are only supported while streaming.
    """
    params = dict(
        model=cfg.model,
        messages=messages,
        max_tokens=cfg.max_tokens,
        extra_body=cfg.extra_sampling,
        **cfg.sampling,
    )
    if on_partial is None:
        out = llm.chat.completions.create(**params)
        choice = out.choices[0]
        return choice.message.content, choice.finish_reason, out.usage, []
    if tools:
        params["tools"] = tools
    calls: dict[int, dict] = {}
    parts: list[str] = []
    finish_reason = usage = None
    shown_at = time.monotonic()
    stream = llm.chat.completions.create(
        **params, stream=True, stream_options={"include_usage": True}
    )
    for chunk in stream:
        usage = chunk.usage or usage
        if not chunk.choices:
            continue
        finish_reason = chunk.choices[0].finish_reason or finish_reason
        for delta in chunk.choices[0].delta.tool_calls or []:
            call = calls.setdefault(delta.index, {"id": "", "name": "", "arguments": ""})
            call["id"] = delta.id or call["id"]
            if delta.function:
                call["name"] += delta.function.name or ""
                call["arguments"] += delta.function.arguments or ""
        if piece := chunk.choices[0].delta.content:
            parts.append(piece)
            if time.monotonic() - shown_at >= STREAM_INTERVAL:
                on_partial("".join(parts))
                shown_at = time.monotonic()
    return "".join(parts), finish_reason, usage, [calls[i] for i in sorted(calls)]


def run_search(call: dict, sources: list[str]) -> str:
    """Execute one tool call, collecting source URLs; failures are reported to the model."""
    try:
        if call["name"] != "web_search":
            return "そのツールはありません。"
        query = json.loads(call["arguments"])["query"]
        if cfg.log_content:
            log.info("search query=%r", query)
        if cfg.search_provider == "ddgs":
            results = search.ddgs_search(query, cfg.ddgs_backend)
        else:
            results = search.brave_search(query, cfg.brave_api_key)
    except Exception as e:  # the message may contain the query, so log only the type
        log.warning("search failed: %s", type(e).__name__)
        return "検索に失敗しました。検索せずに分かる範囲で答えてください。"
    log.info("search results=%d", len(results))
    sources.extend(r["url"] for r in results[:2] if r["url"] not in sources)
    return search.format_results(results)


def generate(messages: list[dict], on_partial: Callable[[str], None] | None):
    """Run the model, letting conversation replies search the web when a provider is configured.

    Returns (content, finish_reason, usage, source_urls).
    """
    sources: list[str] = []
    if on_partial is None or not cfg.search_provider:
        return *request_completion(messages, on_partial)[:3], sources
    chat, searches = list(messages), 0
    while True:
        tools = [search.tool(datetime.now(JST).date())] if searches < MAX_SEARCHES else None
        content, finish_reason, usage, calls = request_completion(chat, on_partial, tools)
        if not calls or tools is None:
            return content, finish_reason, usage, sources
        chat.append(
            {
                "role": "assistant",
                "content": content or "",
                "tool_calls": [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": c["arguments"]},
                    }
                    for c in calls
                ],
            }
        )
        for call in calls:
            searches += 1
            result = (
                run_search(call, sources)
                if searches <= MAX_SEARCHES
                else "検索回数の上限に達しました。"
            )
            chat.append({"role": "tool", "tool_call_id": call["id"], "content": result})


def clean_reply(text: str) -> tuple[str, int]:
    fixed = 0
    if cfg.fix_simplified:
        text, fixed = to_japanese(text)
    return defuse_mentions(text), fixed


def show_partial(channel: str, ts: str) -> Callable[[str], None]:
    """Callback that rewrites the placeholder with the text generated so far."""

    def show(text: str):
        partial = clean_reply(text.strip())[0][:MARKDOWN_LIMIT]
        if not partial:
            return
        try:
            app.client.chat_update(channel=channel, ts=ts, markdown_text=partial + STREAMING_SUFFIX)
        except Exception:  # a missed preview is harmless; the final update still follows
            log.warning("partial update failed channel=%s ts=%s", channel, ts, exc_info=True)

    return show


def complete(
    messages: list[dict], tag: str, on_partial: Callable[[str], None] | None = None
) -> str:
    """Call the LLM and return Slack-ready text (errors become a warning message)."""
    started = time.perf_counter()
    try:
        content, finish_reason, usage, sources = generate(messages, on_partial)
        reply, fixed = clean_reply(finalize_reply(content, finish_reason))
        sources = [url for url in sources if url not in reply][:5]
        if sources:
            reply += "\n\n参考:\n" + "\n".join(f"- {url}" for url in sources)
        log.info(
            "replied %s elapsed=%.1fs prompt_tokens=%s completion_tokens=%s "
            "finish=%s simplified_fixed=%d",
            tag,
            time.perf_counter() - started,
            usage.prompt_tokens if usage else "?",
            usage.completion_tokens if usage else "?",
            finish_reason,
            fixed,
        )
        # Attached file contents must never reach the log.
        if cfg.log_content and not any(MARKER in m["content"] for m in messages[1:]):
            log.info("content in=%r out=%r", messages[-1]["content"], reply)
        return reply
    except Exception as e:
        log.exception("llm failed %s", tag)
        return defuse_mentions(f":warning: LLM呼び出しに失敗しました: `{e}`")


def memory_store():
    if cfg.notion_token:
        return memory.NotionMemory(cfg.notion_token, cfg.notion_page_id)
    return memory.LocalMemory(STATE_DIR / "memory.json")


def latest_request(thread: Thread) -> tuple[str, str]:
    """(user ID, text without attachments) of the message being answered."""
    speaker, _, text = thread.messages[-1]["content"].partition(": ")
    return speaker.strip("<@>"), text.split(f"\n\n{MARKER}")[0]


def with_memory(thread: Thread) -> list[dict]:
    """The thread's messages with the asker's memories added to the system prompt."""
    user, _ = latest_request(thread)
    try:
        section = memory.prompt_section(memory_store().load(), user)
    except Exception as e:  # a memory outage must not block the reply
        log.warning("memory load failed: %s", type(e).__name__)
        return thread.messages
    system, *rest = thread.messages
    return [{**system, "content": system["content"] + section}, *rest]


def memory_reply(thread: Thread) -> str | None:
    """Handle a memory command without calling the model; None if it is not one."""
    user, text = latest_request(thread)
    command = memory.parse_command(text)
    if command is None:
        return None
    try:
        reply = memory.run_command(memory_store(), user, *command)
    except Exception as e:
        log.warning("memory %s failed: %s", command[0], type(e).__name__)
        return ":warning: 記憶の読み書きに失敗しました。"
    log.info("memory command=%s user=%s", command[0], user)
    return defuse_mentions(reply)


def improve_reply(thread: Thread) -> str | None:
    """Handle an improvement request without calling the model; None if it is not one."""
    user, text = latest_request(thread)
    request = improve.parse_command(text)
    if request is None:
        return None
    if not (cfg.owner_user_id and cfg.github_repo):
        return "改善要望の受付は設定されていません。"
    if user != cfg.owner_user_id:
        log.info("improve refused user=%s", user)
        return "改善要望を出せるのは、このボットの管理者だけです。"
    if reason := improve.rejection(request):
        return reason
    try:
        url = improve.create_issue(cfg.github_repo, request)
    except Exception as e:  # the request text stays out of the log
        log.warning("issue creation failed: %s", type(e).__name__)
        return ":warning: Issue の作成に失敗しました。"
    log.info("improve issue=%s", url)
    return f"公開の Issue を作成しました: {url}"


def make_report(channel: str, thread_ts: str | None, say, thread: Thread, topic: str):
    placeholder = say(text=PLACEHOLDER, thread_ts=thread_ts, **NO_UNFURL)
    ts = placeholder["ts"]
    messages = with_memory(thread)
    messages = [*messages[:-1], {"role": "user", "content": report.PROMPT + topic}]
    text = complete(messages, f"channel={channel} report", show_partial(channel, ts))
    if text.startswith(":warning:"):
        post_reply(channel, thread_ts, ts, text)
        return
    try:
        path = report.save(REPORT_DIR, text, topic, datetime.now(JST))
    except OSError:
        log.exception("report save failed")
        post_reply(channel, thread_ts, ts, ":warning: レポートの保存に失敗しました。")
        return
    done = f"レポートを保存しました: `reports/{path.name}`"
    try:
        app.client.files_upload_v2(
            channel=channel,
            thread_ts=thread_ts,
            file=str(path),
            title=report.title_of(text, topic),
        )
    except Exception as e:  # the local copy is what matters; attaching needs files:write
        log.warning("report upload failed: %s", type(e).__name__)
        done += "\n(Slack への添付はできませんでした。`files:write` 権限を確認してください)"
    post_reply(channel, thread_ts, ts, done)


def respond(channel: str, thread_ts: str | None, event_ts: str, say, thread: Thread | None = None):
    thread = thread or fetch_thread(channel, thread_ts)
    if not should_reply(thread, event_ts):
        log.info(
            "skip channel=%s thread=%s event_ts=%s (stale or nothing to answer)",
            channel,
            thread_ts,
            event_ts,
        )
        return
    if (done := memory_reply(thread)) is not None:
        say(text=done, thread_ts=thread_ts, **NO_UNFURL)
        return
    if (done := improve_reply(thread)) is not None:
        say(text=done, thread_ts=thread_ts, **NO_UNFURL)
        return
    if topic := report.parse_command(latest_request(thread)[1]):
        make_report(channel, thread_ts, say, thread, topic)
        return
    placeholder = say(text=PLACEHOLDER, thread_ts=thread_ts, **NO_UNFURL)
    reply = complete(
        with_memory(thread),
        f"channel={channel} thread={thread_ts}",
        show_partial(channel, placeholder["ts"]),
    )
    post_reply(channel, thread_ts, placeholder["ts"], reply)


def post_reply(channel: str, thread_ts: str | None, placeholder_ts: str, reply: str):
    """Replace the placeholder with the first chunk and post the rest in the same thread."""
    first, *rest = split_message(reply, MARKDOWN_LIMIT)
    try:
        app.client.chat_update(channel=channel, ts=placeholder_ts, markdown_text=first)
        for chunk in rest:
            app.client.chat_postMessage(
                channel=channel, thread_ts=thread_ts, markdown_text=chunk, **NO_UNFURL
            )
    except Exception as e:
        log.exception("slack post failed channel=%s thread=%s", channel, thread_ts)
        app.client.chat_update(
            channel=channel,
            ts=placeholder_ts,
            text=f":warning: Slackへの送信に失敗しました: `{e}`",
        )


def on_mention(event, say):
    log.info("event=app_mention channel=%s user=%s", event["channel"], event.get("user"))
    respond(event["channel"], event.get("thread_ts") or event["ts"], event["ts"], say)


def on_message(event, say):
    if event.get("subtype") not in REPLYABLE_SUBTYPES:
        return
    if event.get("bot_id") or event.get("user") == bot_id():
        return
    channel, text = event["channel"], event.get("text", "")
    # app_mention is never delivered for DMs, so DMs are handled here with or without a mention.
    if event.get("channel_type") == "im":
        log.info("event=dm channel=%s user=%s", channel, event.get("user"))
        if thread_ts := event.get("thread_ts"):
            respond(channel, thread_ts, event["ts"], say)
        else:
            respond(channel, None, event["ts"], say, fetch_dm(channel, event["ts"]))
        return
    if f"<@{bot_id()}>" in text:
        return  # handled by app_mention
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


def find_message(channel: str, ts: str) -> dict | None:
    found = app.client.conversations_replies(channel=channel, ts=ts, limit=1)["messages"]
    return next((m for m in found if m["ts"] == ts), None)


def messages_before(channel: str, target: dict) -> list[dict]:
    """The conversation leading up to one of the bot's messages."""
    ts, thread_ts = target["ts"], target.get("thread_ts")
    if thread_ts and thread_ts != ts:
        earlier = fetch_replies(channel, thread_ts, latest_ts=ts)
    elif channel.startswith("D"):
        history = app.client.conversations_history(
            channel=channel,
            latest=ts,
            oldest=str(float(ts) - cfg.dm_history_hours * 3600),
            limit=cfg.max_history,
        )
        earlier = history["messages"][::-1]
    else:
        return []  # a scheduled post
    return [m for m in earlier if float(m["ts"]) < float(ts)]


def regenerate(channel: str, target: dict, before: list[dict]):
    # Earlier chunks of a split reply are not part of the question.
    while before and before[-1].get("user") == bot_id():
        before = before[:-1]
    thread = to_thread(before)
    # Commands have nothing to regenerate (and must not run twice).
    if not thread.ends_with_user:
        return
    request = latest_request(thread)[1]
    if any(m.parse_command(request) for m in (memory, report, improve)):
        return
    ts, thread_ts = target["ts"], target.get("thread_ts")
    app.client.chat_update(channel=channel, ts=ts, markdown_text=PLACEHOLDER)
    reply = complete(
        with_memory(thread), f"channel={channel} regenerate={ts}", show_partial(channel, ts)
    )
    post_reply(channel, thread_ts, ts, reply)


def on_reaction(event):
    """🔁 regenerates and 🗑️ deletes a bot message.

    Only the person the reply answers may do so; posts nobody asked for are open to anyone.
    """
    item, action = event.get("item", {}), event.get("reaction")
    if action not in (REGENERATE, DELETE) or item.get("type") != "message":
        return
    if event.get("item_user") != bot_id():
        return
    channel, ts = item["channel"], item["ts"]
    target = find_message(channel, ts)
    if target is None:
        return
    before = messages_before(channel, target)
    asker = next(
        (m["user"] for m in reversed(before) if m.get("user") != bot_id() and not m.get("bot_id")),
        None,
    )
    if asker and event.get("user") != asker:
        log.info("reaction ignored channel=%s ts=%s user=%s", channel, ts, event.get("user"))
        return
    log.info("event=reaction action=%s channel=%s ts=%s", action, channel, ts)
    if action == DELETE:
        app.client.chat_delete(channel=channel, ts=ts)
    elif asker:
        with _regenerating_lock:
            if ts in _regenerating:
                return
            _regenerating.add(ts)
        try:
            regenerate(channel, target, before)
        finally:
            _regenerating.discard(ts)


def generate_post(kind: str, attempts: int = 3) -> str | None:
    """Generate a scheduled post, regenerating broken output; None if every attempt fails."""
    for attempt in range(1, attempts + 1):
        prompt = prompt_for(kind, datetime.now(JST), _rng)
        recent = trivia_log.load(trivia_path()) if kind == "trivia" else []
        if recent:
            prompt += f"次の人物は最近取り上げたので選ばない: {'、'.join(recent)}。"
        messages = [
            {"role": "system", "content": cfg.system_prompt},
            {"role": "user", "content": prompt},
        ]
        text = complete(messages, f"scheduled={kind} attempt={attempt}")
        if text.startswith(":warning:"):
            reason = "generation_failed"
        else:
            reason = looks_broken(text) or ("repeated_person" if _mentions(text, recent) else None)
            if reason is None:
                return text
        log.warning("scheduled=%s attempt=%d rejected: %s", kind, attempt, reason)
    return None


def trivia_path() -> Path:
    return STATE_DIR / "trivia_people.json"


def _mentions(text: str, names: list[str]) -> bool:
    # Only the opening sentence: a later passing reference to someone else is fine.
    opening = text.split("。")[0]
    return any(name in opening for name in names)


def remember_person(post: str):
    """Ask the model who the post was about, so later posts can avoid them."""
    question = f"次の文章の中心人物の名前だけを、説明を付けずに答えてください。\n\n{post}"
    name = complete([{"role": "user", "content": question}], "trivia-person").strip(" 。\n*")
    if not name.startswith(":warning:") and 0 < len(name) <= 40 and "\n" not in name:
        trivia_log.record(trivia_path(), name)


def post_scheduled(kind: str, channel: str):
    text = generate_post(kind)
    if text is None:
        log.error("scheduled=%s not posted: all attempts rejected", kind)
        return
    for chunk in split_message(text, MARKDOWN_LIMIT):
        app.client.chat_postMessage(channel=channel, markdown_text=chunk)
    log.info("posted scheduled=%s channel=%s", kind, channel)
    if kind == "trivia":
        remember_person(text)


def run_schedule(planner: Planner, channel: str, interval: float = 30.0):
    while True:
        for kind in planner.due(datetime.now(JST)):
            try:
                post_scheduled(kind, channel)
            except Exception:
                log.exception("scheduled=%s failed", kind)
        while planner.skipped:
            log.warning("skipped scheduled=%s at %s (missed)", *_slot_info(planner.skipped.pop()))
        time.sleep(interval)


def _slot_info(slot) -> tuple[str, str]:
    return slot.kind, slot.at.strftime("%Y-%m-%d %H:%M")


def start_schedule():
    if not cfg.schedule_channel:
        log.info("scheduled posts disabled (SCHEDULE_CHANNEL unset)")
        return
    planner = Planner(
        cfg.morning_time,
        cfg.random_posts_per_day,
        cfg.random_window,
        state_path=STATE_DIR / "schedule.json",
    )
    if not planner.restore(datetime.now(JST)):
        planner.due(datetime.now(JST))  # plan today; slots already past are skipped silently
        planner.skipped.clear()
    for slot in planner.pending:
        log.info("planned scheduled=%s at %s", *_slot_info(slot))
    threading.Thread(target=run_schedule, args=(planner, cfg.schedule_channel), daemon=True).start()


def post_main():
    """CLI: valetd-post {morning|trivia} [--dry-run] — generate (and post) one scheduled message."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    setup()
    args = sys.argv[1:]
    kind = next((a for a in args if a in ("morning", "trivia")), "trivia")
    if "--dry-run" in args:
        print(generate_post(kind) or "(all attempts rejected)")
    elif not cfg.schedule_channel:
        sys.exit("SCHEDULE_CHANNEL is not set")
    else:
        post_scheduled(kind, cfg.schedule_channel)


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
    setup()
    handler = SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"])
    handler.connect()
    log.info("connected to Slack Socket Mode as %s (model=%s)", bot_id(), cfg.model)
    start_schedule()
    watch_connection(handler)


if __name__ == "__main__":
    main()
