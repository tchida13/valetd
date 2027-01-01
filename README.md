# valetd

Mac 上の llama.cpp で動かすローカル LLM (Qwen4) と、Slack をつなぐボット。
Slack の Socket Mode で接続するため、公開 URL やサーバーは不要。

- メンション・DM・スレッドでの会話に応答する
- 朝の挨拶と、偉人の豆知識の呟きを定期投稿する
- 推論はすべてローカル (`127.0.0.1`) で完結し、会話内容は外部の LLM API に送られない (Web 検索を有効にした場合、検索語は検索サービスに送られる)

## 構成

```
Slack ──(Socket Mode / WebSocket)── valetd (Python, slack-bolt)
                                       │  OpenAI 互換 API
                                       ▼
                                 llama-server (llama.cpp)
                                 Qwen4-35B-A3B (GGUF, Q4_K_XL)
```

| パス | 役割 |
|---|---|
| `valetd/bot.py` | Slack のイベント処理、LLM 呼び出し、定期投稿スレッド、接続監視 |
| `valetd/config.py` | 環境変数の読み込み |
| `valetd/history.py` | スレッド → チャット履歴の変換、応答要否の判定、長文分割、打ち切りの明示 |
| `valetd/kanji.py` | 応答中の中国語簡体字を日本語表記に置換 |
| `valetd/quality.py` | 定期投稿の検査 (中国語の定型句、モデルの自己訂正の独り言) |
| `valetd/scheduler.py` | 定期投稿の予定計算とプロンプト |
| `scripts/run_llama.sh` | llama-server の起動 |
| `scripts/install-launchd.sh` | llama-server とボットの常駐化 |
| `slack-manifest.yml` | Slack アプリのマニフェスト (権限・イベント) |

## 必要なもの

- Apple Silicon Mac (メモリ 48GB 以上を推奨。モデルだけで約 36GB を使う)
- [Homebrew](https://brew.sh/) で `llama.cpp` と `uv`
- Hugging Face のキャッシュにあるモデル `unsloth/Qwen4-35B-A3B-GGUF` (`UD-Q4_K_XL`)
  - 別の場所の GGUF を使う場合は `.env` の `LLAMA_GGUF` にパスを書く

## セットアップ

1. **Slack アプリを作る**
   - https://api.slack.com/apps → *Create New App* → *From a manifest* → `slack-manifest.yml` を貼り付ける
   - *Install to Workspace* → **Bot User OAuth Token** (`xoxb-`) を控える
   - *Basic Information* → *App-Level Tokens* → `connections:write` 付きで作成し、トークン (`xapp-`) を控える
2. **設定ファイルを作る**
   ```sh
   cp .env.example .env   # 2 つのトークンを書き込む
   uv sync
   ```
3. **起動する** (お試し。常駐させる場合は「常駐運用」を参照)
   ```sh
   scripts/run_llama.sh          # ターミナル A。curl localhost:8080/health が ok になるまで待つ
   uv run valetd                 # ターミナル B
   ```
4. **Slack で話しかける**: チャンネルで `/invite @<ボットの表示名>` し、メンションする

## 動作

### 会話
| きっかけ | 動作 |
|---|---|
| チャンネルでメンション | スレッドで返信 |
| ボットが返信済みのスレッドへの書き込み | メンションなしで返信を続ける |
| ボットの投稿に 🔁 | 同じ質問への回答を作り直して書き換える (分割された返信は、付けた投稿だけを書き換える) |
| ボットの投稿に 🗑️ | その投稿を削除する (🔁 と 🗑️ は質問した本人のみ。定期投稿は誰でも削除できる) |
| DM | 常に返信。直近 `DM_HISTORY_HOURS` 時間の会話を踏まえ、DM に直接返す (スレッド内の発言にはそのスレッドで返す) |

- モデルの出力に含まれる一斉メンション (`<!channel>` など) は無効化する (定期投稿も同じ)
- 添付されたテキストファイル (200KB まで、スレッド全体で 12,000 文字まで) は内容を読んで答える。`files:read` 権限が必要。内容はログに出さない
- `SEARCH_PROVIDER` を設定すると、会話の返信で必要に応じて Web を検索し (1 回答につき最大 3 回、結果の抜粋のみ使う)、参照元の URL を末尾に付ける。定期投稿では検索しない
- 返信は「…考え中」を投稿し、生成中は約 3 秒ごとに途中経過へ書き換え、最後に完成した回答にする
- スレッドの履歴 (最初の発言と直近の発言で最大 `MAX_HISTORY` 件) を文脈として渡す
- 返信と定期投稿は Markdown として表示する。11,000 文字を超える返信は複数のメッセージに分割する (コードブロックは分割位置で閉じて開き直す)
- 生成上限に達して途中で切れた場合は、末尾にその旨を明記する
- より新しい発言がスレッドにある古いイベント (再接続時の再送など) には返信しない

### レポート
メンションや DM で `レポート：<テーマ>` と書くと、HTML のレポートを作って `reports/` に保存し、Slack にも添付する。

- スレッドの会話と記憶を踏まえる。Web 検索が有効なら検索も使う
- 添付には `files:write` 権限が必要 (なくても `reports/` には保存される)
- 見た目は Dracula 風の配色で、目次と要約の枠が付く。印刷すると白背景になる
- 生の HTML と画像は無効にしており、開いても外部への通信やスクリプトの実行は起きない

### 改善要望
メンションや DM で `改善：<要望>` と書くと、GitHub の Issue を作って URL を返す。実装やマージは自動では行わない。

- `.env` に `OWNER_USER_ID` (自分の Slack ユーザー ID) と `GITHUB_REPO` (`owner/name`) を設定する。使えるのはその利用者だけ
- Issue の作成には、ボットを動かすユーザーの `gh` のログインを使う
- 公開リポジトリでは Issue も公開される。送った文章がそのまま載る。トークンやメールアドレスらしき文字列があると拒否するが、完全ではない

### 記憶
| 発言 (メンションや DM で) | 動作 |
|---|---|
| `覚えて：<内容>` | 内容を保存する (500 文字まで) |
| `忘れて：<言葉>` | その言葉を含む自分の記憶を削除する |
| `記憶一覧` | 自分の記憶を表示する |

- 記憶は発言者ごとに分け、その人への返信でだけ参照する。チャンネルの返信に内容が現れることがある
- 保存先は既定で `state/memory.json`。Web 検索が有効な場合、記憶の内容が検索語に含まれうる

#### Notion に保存する
1. [開発者ポータル](https://app.notion.com/developers/connections) で *New connection* → 認証方法 *API token* で接続を作る (ワークスペースのオーナーのみ)
2. *Configuration* タブで *Read content*・*Insert content*・*Update content* を有効にし、*API token* をコピーする
3. 記憶用のページを作り、ページ右上の `•••` → *Connections* → *+ Add connection* でこの接続を追加する
4. `.env` に `NOTION_TOKEN` と `NOTION_PAGE_ID` (ページの URL でよい) を書き、ボットを再起動する

1 件がページの箇条書き 1 行 (`[ユーザー ID] 内容`) になる。Notion 上で編集・削除でき、`[ユーザー ID]` のない行は全員の記憶として扱う。内容は Notion に送られる。切り替え前のローカルの記憶は移行しない。

### 定期投稿
`SCHEDULE_CHANNEL` を設定すると有効になる。

| 種類 | 時刻 | 内容 |
|---|---|---|
| 朝の挨拶 | 毎日 `MORNING_TIME` (JST) | 曜日を踏まえた短い挨拶 |
| 呟き | 1 日 `RANDOM_POSTS_PER_DAY` 回、`RANDOM_WINDOW` 内のランダムな時刻 | 哲学・科学などの偉人の豆知識 (直近 30 人は避ける。`state/trivia_people.json` に記録) |

- 当日の予定は `state/schedule.json` に保存し、再起動しても引き継ぐ (設定を変えた場合は組み直す)
- 予定は起動時と日付が変わったときに決まり、`logs/bot.log` に `planned ...` として出る
- 予定時刻を 10 分以上過ぎた枠 (Mac のスリープ中など) は、遅れて投稿せずに飛ばす
- 生成結果を検査し、中国語の定型句やモデルの書き直しの独り言 (`Draft:`、`wait` など) があれば作り直す。3 回とも不合格なら投稿しない
- 1 件だけ試す: `uv run valetd-post trivia --dry-run` (`--dry-run` を外すと実際に投稿する。`morning` も指定可)

### 日本語の品質対策
Qwen は日本語の文章に中国語の簡体字を混ぜることがある。次の順で抑えている。

1. システムプロンプトでの言語の指示
2. サンプリング設定 (`TEMPERATURE` を既定 0.7 に下げる)
3. 出力後の置換 (`FIX_SIMPLIFIED`)。日本語で使わない字 (Shift_JIS に含まれない字) だけを置換し、正しい日本語とコードは変えない
4. 定期投稿のみ、投稿前の検査と作り直し

事実の誤り (年号・人名など) はモデルの限界で、設定では防げない。

## 設定 (`.env`)

`.env` は git 管理外。変更後はボットの再起動で反映される (llama-server の項目は llama-server の再起動)。

### Slack
| 変数 | 既定 | 説明 |
|---|---|---|
| `SLACK_BOT_TOKEN` | (必須) | Bot User OAuth Token (`xoxb-`) |
| `SLACK_APP_TOKEN` | (必須) | App-Level Token (`xapp-`、`connections:write`) |

### llama-server
| 変数 | 既定 | 説明 |
|---|---|---|
| `LLAMA_BASE_URL` | `http://127.0.0.1:8080/v1` | ボットが接続する API |
| `LLAMA_MODEL` | `qwen4` | モデルの別名 |
| `LLAMA_PORT` | `8080` | 待ち受けポート |
| `LLAMA_CTX` | `32768` | コンテキスト長 |
| `LLAMA_REASONING_BUDGET` | `2048` | 推論 (thinking) に使うトークンの上限。`-1` で無制限 |
| `LLAMA_GGUF` | Hugging Face キャッシュ内の Qwen4 | 使う GGUF ファイルのパス |

### 応答
| 変数 | 既定 | 説明 |
|---|---|---|
| `SYSTEM_PROMPT` | `You are a helpful assistant.` | システムプロンプト。複数行はダブルクォートで囲む |
| `LANGUAGE_GUARD` | 簡体字を使わない指示 | システムプロンプトの末尾に追記する文。空にすると無効 |
| `SEARCH_PROVIDER` | (空 = 無効) | `ddgs` (キー不要の非公式ライブラリ。失敗しやすく、3 回まで試し直してもだめなら検索せずに答える) か `brave`。`BRAVE_API_KEY` だけを設定した場合は `brave` |
| `DDGS_BACKEND` | `yahoo,duckduckgo,brave` | `ddgs` が使う検索元 (カンマ区切り)。検索語は指定した複数の検索サイトに送られうる |
| `BRAVE_API_KEY` | (空 = 無効) | [Brave Search API](https://brave.com/search/api/) のキー。料金と利用条件は公式ページで確認する。モデルが作った検索語 (会話の内容を含みうる) が Brave に送られる。`ddgs` でも検索元に同じように送られる |
| `NOTION_TOKEN` / `NOTION_PAGE_ID` | (空 = ローカル保存) | 記憶の保存先を Notion のページにする |
| `DM_HISTORY_HOURS` | `6` | DM で文脈に含める時間の幅 (時間) |
| `MAX_HISTORY` | `30` | 文脈に含めるスレッドのメッセージ数 |
| `MAX_TOKENS` | `8192` | 1 回の生成の上限 (推論を含む) |
| `LLM_TIMEOUT` | `300` | LLM の応答を待つ上限 (秒。途中表示中は無応答の時間)。超えるとエラーを表示し、再試行しない |
| `FIX_SIMPLIFIED` | `1` | 簡体字の置換。`0` で無効 |
| `LOG_CONTENT` | `0` | `1` でメッセージ本文もログに出す |

### サンプリング
| 変数 | 既定 |
|---|---|
| `TEMPERATURE` | `0.7` |
| `TOP_P` | `0.8` |
| `TOP_K` | `20` |
| `MIN_P` | `0` |
| `PRESENCE_PENALTY` | `0` |

### 定期投稿
| 変数 | 既定 | 説明 |
|---|---|---|
| `SCHEDULE_CHANNEL` | (空 = 無効) | 投稿先のチャンネル ID (`C` で始まる。Slack のチャンネル詳細の最下部に表示) |
| `MORNING_TIME` | `08:00` | 朝の挨拶の時刻 (JST) |
| `RANDOM_POSTS_PER_DAY` | `2` | 1 日の呟きの回数 |
| `RANDOM_WINDOW` | `10-21` | 呟きを投稿する時間帯 (時、JST) |

## 常駐運用 (launchd)

```sh
scripts/install-launchd.sh     # llama-server とボットを LaunchAgent として登録
scripts/uninstall-launchd.sh   # 解除して停止
```

- ログイン時に自動で起動し、落ちたら再起動する (`KeepAlive`)
- Socket Mode の接続が約 2 分切れたままなら、ボットは自分で終了し launchd が再起動する
- LaunchAgent はログイン後に動く。Mac の再起動後はログインが必要 (自動ログインを設定すれば無人で運用できる)
- 蓋を閉じても止めない場合 (AC 電源推奨): `sudo pmset -a disablesleep 1`。戻すときは `sudo pmset -a disablesleep 0`

- ログは 1 時間ごとに確認し、10MB を超えたら `bot.log.1` などに退避する (3 世代まで)。反映には `scripts/install-launchd.sh` の再実行が必要

### 状態確認・操作
```sh
launchctl list | grep valetd                              # PID と直近の終了コード
curl -s localhost:8080/health                             # llama-server の死活
tail -f logs/bot.log                                      # ボットのログ
tail -f logs/llama.log | grep --line-buffered n_gen       # 生成の進み具合
launchctl kickstart -k gui/$(id -u)/com.valetd.bot        # ボットを再起動 (設定変更の反映)
launchctl kickstart -k gui/$(id -u)/com.valetd.llama      # llama-server を再起動
```

### ログの見方 (`logs/bot.log`)
| 行 | 意味 |
|---|---|
| `connected to Slack Socket Mode` | 起動・再接続した |
| `event=app_mention` / `event=dm` / `event=thread_followup` | 受信したイベント |
| `replied ... elapsed= completion_tokens= finish= simplified_fixed=` | 生成の所要時間、トークン数、終了理由、簡体字の置換件数 |
| `skip ... (stale or nothing to answer)` | 古いイベントなので返信しなかった |
| `planned` / `posted` / `rejected` / `skipped scheduled=` | 定期投稿の予定、投稿、検査で作り直し、時刻超過で省略 |

## トラブルシュート

| 症状 | 確認すること |
|---|---|
| ボットが反応しない | `launchctl list \| grep valetd` で PID があるか。`logs/bot.log` に `connected` があるか。チャンネルにボットを招待したか |
| 「LLM呼び出しに失敗しました」 | `curl localhost:8080/health`。llama-server の起動直後はモデルの読み込みに 1 分ほどかかる |
| 返信が「生成上限に達したため…」で終わる | `MAX_TOKENS` を上げるか、`LLAMA_REASONING_BUDGET` を下げる |
| 簡体字が混ざる | `FIX_SIMPLIFIED=1` か。置換表 (`valetd/kanji.py`) にない字は残る |
| 定期投稿されない | `SCHEDULE_CHANNEL` が設定されているか。`logs/bot.log` の `planned` / `skipped` / `rejected` |

## 開発

開発フロー (Issue 起点、GitHub Flow ライト、Conventional Commits)、機密情報の扱い、コマンドは [AGENTS.md](AGENTS.md) を参照。

```sh
uv sync
scripts/setup-hooks.sh       # git hooks (gitleaks・ruff・コミットメッセージ検査)
uv run ruff check . && uv run ruff format --check . && uv run pytest
```
