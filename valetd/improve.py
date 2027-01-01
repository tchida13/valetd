"""File a GitHub issue for an improvement requested in Slack (`改善：<要望>`)."""

import html
import re
import subprocess

_COMMAND_RE = re.compile(r"改善\s*[：:]\s*(.+)", re.DOTALL)

# The repository is public: refuse anything that looks like a credential or an address.
_SECRET_RE = re.compile(
    r"xox[a-z]-|xapp-|gh[pousr]_[A-Za-z0-9]{20}|github_pat_|sk-[A-Za-z0-9_-]{20}|ntn_|secret_"
    r"|PRIVATE KEY|[\w.+-]+@[\w-]+\.\w+"
)

MAX_LENGTH = 2000


def parse_command(text: str) -> str | None:
    """The request if the whole message asks for an improvement."""
    m = _COMMAND_RE.fullmatch(text.strip())
    return html.unescape(m[1].strip()) if m else None


def rejection(request: str) -> str | None:
    """Why the request must not be published, if it must not."""
    if len(request) > MAX_LENGTH:
        return f"要望は {MAX_LENGTH} 文字以内にしてください。"
    if _SECRET_RE.search(request):
        return "トークンやメールアドレスらしき文字列があるため、公開の Issue にはできません。"
    return None


def create_issue(repo: str, request: str) -> str:
    """Create the issue with the gh CLI and return its URL."""
    # Slack text never reaches a shell, and the code fence keeps GitHub from notifying anyone.
    title = "feat: " + request.splitlines()[0][:60].replace("@", "\uff20")
    fenced = request.replace("~~~~", "~~~")
    body = f"Slack から作成した改善要望です。\n\n~~~~text\n{fenced}\n~~~~\n"
    done = subprocess.run(  # noqa: S603 - fixed argv, no shell
        ["gh", "issue", "create", "--repo", repo, "--title", title, "--body-file", "-"],  # noqa: S607 - found on PATH
        input=body,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return done.stdout.strip().splitlines()[-1]
