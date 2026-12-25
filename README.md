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
- Scheduled posts to `SCHEDULE_CHANNEL`: a morning greeting at `MORNING_TIME` (JST) and
  `RANDOM_POSTS_PER_DAY` trivia posts at random times within `RANDOM_WINDOW`.
  Slots missed by more than 10 min (e.g. the Mac was asleep) are skipped.
  Try one without posting: `uv run valetd-post trivia --dry-run`.

## 常駐運用 (launchd)
```sh
scripts/install-launchd.sh     # llama-server と bot を LaunchAgent として登録 (ログイン時に自動起動、落ちたら再起動)
scripts/uninstall-launchd.sh   # 解除
launchctl print gui/$(id -u)/com.valetd.bot | head   # 状態確認
tail -f logs/bot.log logs/llama.log
```
- 蓋を閉じても止めない場合 (AC 電源推奨): `sudo pmset -a disablesleep 1`。戻す: `sudo pmset -a disablesleep 0`
- Socket Mode が約2分間切れたままならボットは自ら終了し、launchd が再起動する。
- LaunchAgent はログイン後に動く。再起動後はログインが必要 (自動ログインを設定すると無人運用できる)。
