"""Minimal stand-ins for the Slack and LLM clients."""

from types import SimpleNamespace


class FakeSlack:
    def __init__(self, replies=None):
        self.replies = replies or []
        self.calls: list[tuple[str, dict]] = []

    def auth_test(self):
        return {"user_id": "UBOT"}

    def conversations_replies(self, **kw):
        self.calls.append(("replies", kw))
        return {"messages": self.replies}

    def conversations_history(self, **kw):
        self.calls.append(("history", kw))
        return {"messages": self.replies[::-1]}  # Slack returns newest first

    def chat_update(self, **kw):
        self.calls.append(("update", kw))
        return {"ok": True}

    def chat_postMessage(self, **kw):
        self.calls.append(("post", kw))
        return {"ok": True, "ts": "99.0"}

    def of(self, name):
        return [kw for n, kw in self.calls if n == name]


class FakeLLM:
    def __init__(self, content="answer", finish_reason="stop"):
        self.requests: list[dict] = []
        self.content, self.finish_reason = content, finish_reason
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.requests.append(kw)
        if kw.get("stream"):
            return self._stream()
        message = SimpleNamespace(content=self.content, tool_calls=None)
        choice = SimpleNamespace(message=message, finish_reason=self.finish_reason)
        return SimpleNamespace(choices=[choice], usage=None)

    def _stream(self):
        for i, piece in enumerate(self.content):
            reason = self.finish_reason if i == len(self.content) - 1 else None
            delta = SimpleNamespace(content=piece, tool_calls=None)
            choice = SimpleNamespace(delta=delta, finish_reason=reason)
            yield SimpleNamespace(choices=[choice], usage=None)


class FakeSay:
    def __init__(self):
        self.calls: list[dict] = []

    def __call__(self, **kw):
        self.calls.append(kw)
        return {"ts": "50.0"}
