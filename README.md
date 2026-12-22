# valetd

Slack (Socket Mode) ↔ llama.cpp (Qwen4) bridge running on this Mac.

## Setup
1. https://api.slack.com/apps → *Create New App → From manifest* → paste `slack-manifest.yml`.
2. Install to workspace → copy **Bot token** (`xoxb-`). *Basic Information → App-Level Tokens* → create with `connections:write` (`xapp-`).
3. `cp .env.example .env` and fill both tokens.
4. Terminal A: `scripts/run_llama.sh`  (check: `curl localhost:8080/v1/models`)
5. Terminal B: `uv run valetd`
6. Invite the bot to a channel (`/invite @valetd`) and mention it.

## Behaviour
- `@valetd ...` in a channel → replies in thread.
- Any message in a thread where the bot already replied → bot continues (no mention needed).
- DMs → always replied to.
