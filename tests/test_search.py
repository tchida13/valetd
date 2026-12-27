import json
from types import SimpleNamespace as NS

from valetd import bot, search
from valetd.config import Config

RESULT = {"title": "t", "url": "https://example.com/a", "snippet": "s"}


def chunk(content=None, tool_calls=None, finish=None):
    delta = NS(content=content, tool_calls=tool_calls)
    return NS(choices=[NS(delta=delta, finish_reason=finish)], usage=None)


def tool_call(query):
    function = NS(name="web_search", arguments=json.dumps({"query": query}))
    return chunk(tool_calls=[NS(index=0, id="c1", function=function)], finish="tool_calls")


def script(env, monkeypatch, *rounds):
    pending = list(rounds)

    def create(**kw):
        env.llm.requests.append({**kw, "messages": list(kw["messages"])})
        return iter(pending.pop(0))

    monkeypatch.setattr(env.llm.chat.completions, "create", create)
    monkeypatch.setattr(bot, "cfg", Config(search_provider="brave", brave_api_key="k"))


def ask():
    return bot.complete([{"role": "user", "content": "q"}], "t", lambda text: None)


def test_search_result_is_fed_back_and_source_is_listed(env, monkeypatch):
    script(env, monkeypatch, [tool_call("天気")], [chunk("晴れ", finish="stop")])
    monkeypatch.setattr(search, "brave_search", lambda q, key: [RESULT])
    assert ask() == "晴れ\n\n参考:\n- https://example.com/a"
    assert env.llm.requests[1]["messages"][-1]["role"] == "tool"


def test_search_is_capped_and_failures_do_not_break_the_reply(env, monkeypatch):
    rounds = [[tool_call("x")]] * bot.MAX_SEARCHES + [[chunk("不明", finish="stop")]]
    script(env, monkeypatch, *rounds)

    def fail(q, key):
        raise OSError

    monkeypatch.setattr(search, "brave_search", fail)
    assert ask() == "不明"
    assert "tools" not in env.llm.requests[-1]


def test_no_tools_without_a_key(env):
    bot.complete([{"role": "user", "content": "q"}], "t", lambda text: None)
    assert "tools" not in env.llm.requests[0]


def test_url_already_in_the_answer_is_not_listed_again(env, monkeypatch):
    answer = f"晴れ {RESULT['url']}"
    script(env, monkeypatch, [tool_call("天気")], [chunk(answer, finish="stop")])
    monkeypatch.setattr(search, "brave_search", lambda q, key: [RESULT])
    assert ask() == answer
