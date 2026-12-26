"""Keep model output from notifying whole channels or user groups."""

import re

_MASS_MENTION_RE = re.compile(r"<!(channel|here|everyone|subteam\^[A-Z0-9]+)(?:\|[^>]*)?>")


def defuse_mentions(text: str) -> str:
    """Turn <!channel>-style markup into inert text (the zero-width space blocks linking)."""
    return _MASS_MENTION_RE.sub(lambda m: "@\u200b" + m[1].split("^")[0], text)
