"""Settings read from environment variables (no I/O at import time)."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import time

from valetd.scheduler import parse_hhmm, parse_window
from valetd.search import PROVIDERS

DEFAULT_LANGUAGE_GUARD = (
    "日本語で答えるときは日本語の漢字（常用漢字）だけを使い、"
    "中国語の簡体字・繁体字を混ぜないでください。"
)


def _search_provider(env: Mapping[str, str]) -> str:
    # A Brave key on its own keeps enabling Brave search.
    key = env.get("BRAVE_API_KEY", "")
    provider = env.get("SEARCH_PROVIDER") or ("brave" if key else "")
    if provider and provider not in PROVIDERS:
        raise ValueError(f"invalid SEARCH_PROVIDER: {provider}")
    if provider == "brave" and not key:
        raise ValueError("SEARCH_PROVIDER=brave requires BRAVE_API_KEY")
    return provider


def _notion_page_id(env: Mapping[str, str]) -> str:
    """Accept a page ID or a page URL (the ID is its last 32 hex digits)."""
    value = env.get("NOTION_PAGE_ID", "")
    if bool(value) != bool(env.get("NOTION_TOKEN")):
        raise ValueError("set both NOTION_TOKEN and NOTION_PAGE_ID, or neither")
    if not value:
        return ""
    found = re.search(r"[0-9a-f]{32}$", value.split("?")[0].rstrip("/").replace("-", "").lower())
    if not found:
        raise ValueError("NOTION_PAGE_ID does not contain a page ID")
    return found[0]


@dataclass(frozen=True)
class Config:
    model: str = "qwen4"
    base_url: str = "http://127.0.0.1:8080/v1"
    system_prompt: str = "You are a helpful assistant."
    llm_timeout: float = 300.0
    brave_api_key: str = field(default="", repr=False)
    search_provider: str = ""  # "brave" or "ddgs"; empty disables web search
    ddgs_backend: str = "yahoo,duckduckgo,brave"
    dm_history_hours: float = 6.0
    notion_token: str = field(default="", repr=False)  # empty keeps memories in a local file
    notion_page_id: str = ""
    max_history: int = 30
    max_tokens: int = 8192
    log_content: bool = False
    fix_simplified: bool = True
    # Sampling (llama.cpp's own defaults otherwise; Qwen drifts into Chinese at temperature 1.0).
    sampling: dict = field(default_factory=dict)
    extra_sampling: dict = field(default_factory=dict)
    owner_user_id: str = ""  # the only user who may request improvements; empty disables
    github_repo: str = ""  # "owner/name" for improvement issues
    schedule_channel: str = ""
    morning_time: time = time(8, 0)
    random_posts_per_day: int = 2
    random_window: tuple[int, int] = (10, 21)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Config":
        prompt = env.get("SYSTEM_PROMPT", cls.system_prompt)
        guard = env.get("LANGUAGE_GUARD", DEFAULT_LANGUAGE_GUARD)
        return cls(
            model=env.get("LLAMA_MODEL", cls.model),
            base_url=env.get("LLAMA_BASE_URL", cls.base_url),
            system_prompt=f"{prompt}\n{guard}" if guard else prompt,
            llm_timeout=float(env.get("LLM_TIMEOUT", cls.llm_timeout)),
            brave_api_key=env.get("BRAVE_API_KEY", ""),
            search_provider=_search_provider(env),
            ddgs_backend=env.get("DDGS_BACKEND") or cls.ddgs_backend,
            notion_token=env.get("NOTION_TOKEN", ""),
            notion_page_id=_notion_page_id(env),
            dm_history_hours=float(env.get("DM_HISTORY_HOURS", cls.dm_history_hours)),
            max_history=int(env.get("MAX_HISTORY", cls.max_history)),
            max_tokens=int(env.get("MAX_TOKENS", cls.max_tokens)),
            log_content=env.get("LOG_CONTENT") == "1",
            fix_simplified=env.get("FIX_SIMPLIFIED", "1") != "0",
            sampling={
                "temperature": float(env.get("TEMPERATURE", "0.7")),
                "top_p": float(env.get("TOP_P", "0.8")),
                "presence_penalty": float(env.get("PRESENCE_PENALTY", "0")),
            },
            extra_sampling={
                "top_k": int(env.get("TOP_K", "20")),
                "min_p": float(env.get("MIN_P", "0")),
            },
            owner_user_id=env.get("OWNER_USER_ID", ""),
            github_repo=env.get("GITHUB_REPO", ""),
            schedule_channel=env.get("SCHEDULE_CHANNEL", ""),
            morning_time=parse_hhmm(env.get("MORNING_TIME", "08:00")),
            random_posts_per_day=int(env.get("RANDOM_POSTS_PER_DAY", cls.random_posts_per_day)),
            random_window=parse_window(env.get("RANDOM_WINDOW", "10-21")),
        )
