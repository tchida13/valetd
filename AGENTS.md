# AGENTS.md

Slack (Socket Mode) ↔ ローカル llama.cpp (Qwen4) ブリッジ。詳細は README.md。

## 開発フロー (GitHub Flow ライト)
1. **必ず Issue を起点にする。** 作業前に Issue がなければ作成する（テンプレート使用）。
2. `main` から作業ブランチを切る: `<type>/<issue番号>-<短い説明>` 例: `feat/12-thread-followup`
3. 実装 → コミット → push → PR 作成。PR 本文に `Closes #<issue番号>` を書く。
4. CI がすべて green になってから squash merge。`main` へ直接 push しない。
5. 1 PR = 1 Issue = 1 目的。小さく保つ。

## コミット規約 (Conventional Commits)
`<type>(<scope>)?: <説明>` 例: `feat(bot): add DM support`
- type: `feat` `fix` `docs` `style` `refactor` `perf` `test` `build` `ci` `chore` `revert`
- 破壊的変更は `!` か `BREAKING CHANGE:` フッター。
- PR タイトルも同じ形式にする（squash merge でそのままコミットになる）。
- `scripts/hooks/commit-msg` がローカルで検査する。

## 機密情報
- `.env`、トークン (`xoxb-` `xapp-`)、秘密鍵、モデル/ログ出力を **絶対にコミット・push しない。**
- 設定値は環境変数 / `.env`（git 管理外）で渡す。サンプルは `.env.example` にダミー値のみ。
- 多層防御: `.gitignore` → pre-commit の gitleaks → CI の gitleaks。
- 誤ってコミットしたら、push 済みかを問わずトークンを **即失効・再発行** する。履歴の書き換えだけで済ませない。
- Issue / PR / ログにトークンや個人情報を貼らない。

## セットアップ
```sh
uv sync
brew install gitleaks       # pre-commit のシークレット検査に必要
scripts/setup-hooks.sh      # git hooks を有効化
```

## コマンド
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`（CI は `--check`）
- Test: `uv run pytest`
- 実行: `scripts/run_llama.sh` と `uv run valetd`

## コード方針
- Python 3.11+、型ヒントを付ける。依存追加は最小限。
- Slack 側の挙動を変える場合は README の Behaviour と `slack-manifest.yml` を同期する。
- ネットワーク/LLM 呼び出しはテストでモックする。
