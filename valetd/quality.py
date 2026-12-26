"""Detect broken generations before they are posted unattended."""

import re

_CODE_RE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.DOTALL)

_CHECKS: list[tuple[str, re.Pattern[str]]] = [
    # Chinese stock phrases the model slips into when stating the date/time.
    ("chinese_phrase", re.compile(r"[现現]在是|今天是")),
    # The model correcting itself in the visible answer ("Wait —", "Draft:", "Let me rewrite").
    (
        "self_correction",
        re.compile(
            r"(?im)^\s*(?:ok\s+)?(?:draft|final(?:\s+answer)?(?:\s+text)?)\s*:"
            r"|\b(?:wait|let me|i keep|must fix|rewrite|write properly|compose carefully)\b"
        ),
    ),
]


def looks_broken(text: str) -> str | None:
    """Return the name of the first failed check, or None if the text looks fine.

    Code blocks and inline code are ignored.
    """
    prose = _CODE_RE.sub("", text)
    for name, pattern in _CHECKS:
        if pattern.search(prose):
            return name
    return None
