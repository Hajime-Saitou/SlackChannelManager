# Slack Channel Manager

Slackチャンネルに参加しているユーザーを管理するためのWebアプリケーションです。  

## 主な機能

- **ワークスペース切替**: 複数のSlackワークスペース（およびデモ用ワークスペース）をヘッダーから即座に切替可能
- **チャンネル視点での管理**: チャンネルを選択し、参加中ユーザーの削除・未参加ユーザーの追加（個別・一括）
- **ユーザー視点での管理**: ユーザーを選択し、参加中チャンネルからの削除・未参加チャンネルへの追加（個別・一括）
- **JSON設定管理UI**: Web画面上からワークスペースの追加・編集・削除・接続テスト・`config.json` 再読込が可能
- **デモモード内蔵**: トークンなしでも `demo_data.json` を使って全機能をローカルで確認可能
- **操作履歴ログ**: ユーザー追加・削除の結果を `logs/audit_log.json` に記録し、画面から確認可能

## ファイル構成

```text
SlackChannelManager/
├── app.py                  # ローカルWebサーバー / REST API エントリポイント
├── config_loader.py        # JSON設定ファイルの読み込み・検証・アトミック保存
├── slack_client.py         # Slack Web APIクライアント + デモモードのバックエンド
├── config.example.json     # 設定ファイルテンプレート（config.json にコピーして利用）
├── demo_data.json          # デモモード用サンプルデータ
├── templates/
│   └── index.html          # メインWeb UI
├── static/
│   ├── style.css           # スタイルシート
│   └── app.js              # UI操作用スクリプト（外部フレームワークなし）
├── tests/
│   └── test_app.py         # 自動テスト（unittest）
└── requirements.txt        # オプション依存（slack_sdk）
```

## クイックスタート（ローカルサーバー起動）

### 0. 仮想環境（venv）のセットアップ

環境を分離するため、プロジェクト直下の `.venv` を利用します。

```
# 初回のみ: 仮想環境を作成して依存パッケージをインストール
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 1. そのまま起動（デモモード）

app.pyを実行すればサーバーが起動します。
ブラウザで `http://127.0.0.1:8000/` を開いてください。

```
py app.py
```

openオプションを指定すればサーバー起動時にブラウザも一緒に立ち上げます。

```
py app.py --open
```

なお、app.py実行時に `config.json` が存在しない場合、
デモ用のワークスペースを利用して起動します。
デモモードではユーザー管理をメモリ上で行い、操作のイメージを掴むことができます。

### 2. 実Slackワークスペースと接続する

1. `config.example.json` をコピーして `config.json` を作成します。（`.gitignore` によりGit管理外となります）。
2. `config.json` を編集するか、Web画面右上の **「⚙ 設定」** ボタンから管理したいワークスペースを追加・編集します。

```json
{
  "server": {
    "host": "127.0.0.1",
    "port": 8000,
    "open_browser": false
  },
  "defaults": {
    "include_private_channels": true,
    "include_archived_channels": false,
    "include_bots": false,
    "include_deactivated": false,
    "request_timeout_sec": 15,
    "audit_log_path": "logs/audit_log.json"
  },
  "workspaces": [
    {
      "id": "ws-dev",
      "name": "開発ワークスペース",
      "mode": "slack",
      "token": "${SLACK_TOKEN_DEV}",
      "description": "環境変数 SLACK_TOKEN_DEV からトークンを読み込みます"
    },
    {
      "id": "demo-product",
      "name": "プロダクト開発 (デモ)",
      "mode": "demo",
      "token": "",
      "description": "動作確認用サンプル"
    }
  ]
}
```

> **トークンの記述方法**: `config.json` に直接 `xoxb-...` / `xoxp-...` を書くことも、`${ENV_VAR_NAME}` の形式で環境変数を参照することもできます。Web画面のAPIレスポンスではトークンは常にマスク表示されます。

## 必要なSlack App OAuthスコープと推奨設定

> **重要**: 管理者権限のあるユーザーがSlack Appを作成した場合でも、**Bot Token (`xoxb-...`) は管理者としては扱われません**（一般ユーザー以下の扱いになります）。  
> ユーザー削除やゲスト招待を安定して行うには、管理者権限を持つユーザーの **User Token (`xoxp-...`)** の利用を推奨します。

### 推奨: User Token (`xoxp-...`) を利用する場合
Slack Apps管理画面の **OAuth & Permissions > User Token Scopes** に以下を追加し、必ず **Reinstall to Workspace** を実行して `xoxp-...` トークンを `config.json` に設定してください。

- `channels:read` — パブリックチャンネル一覧・ユーザー取得
- `channels:write` — パブリックチャンネルへの招待・削除（必要に応じて `channels:write.invites` も追加）
- `groups:read` — プライベートチャンネル一覧・ユーザー取得
- `groups:write` — プライベートチャンネルへの招待・削除（必要に応じて `groups:write.invites` も追加）
- `users:read` — ユーザー一覧・Slack Connect参加者プロフィールの取得
- `users:read.email` — （任意）メールアドレス表示

Slack Connectチャンネルでは、通常のユーザー一覧に見つからない参加者について `users.info` でプロフィールを補完します。プロフィールを取得できない場合も参加者IDを表示します。参照対象は取得できた共有チャンネル参加者であり、接続先ワークスペースの全ユーザー一覧ではありません。

> **注意**: User Tokenで操作できるのは、トークン発行ユーザーが参加している（または権限を持つ）チャンネルに限られます。また、`#general` などデフォルトチャンネルからのユーザー削除はSlackの仕様上禁止されています。

### Bot Token (`xoxb-...`) を利用する場合
**OAuth & Permissions > Bot Token Scopes** に以下を追加し、**Reinstall to Workspace** を実行します。

- `channels:read` — パブリックチャンネル一覧・ユーザー取得
- `channels:join` — 未参加パブリックチャンネルへの自動参加（`not_in_channel` 時の自動リトライ用）
- `channels:manage` / `channels:write.invites` — パブリックチャンネルへの招待・削除
- `groups:read` — プライベートチャンネル一覧・ユーザー取得
- `groups:write` / `groups:write.invites` — プライベートチャンネルへの招待・削除
- `users:read` — ユーザー一覧・Slack Connect参加者プロフィールの取得
- `users:read.email` — （任意）メールアドレス表示

Slack Connect参加者のプロフィール情報はSlack側のアクセス制御により取得できない場合があります。その場合、アプリには参加者IDが表示されます。

### よくあるエラーと対処法

| エラーコード | 主な原因 | 対処法 |
| --- | --- | --- |
| `not_in_channel` | 操作元のBotまたはユーザーが対象チャンネルに参加していない | パブリックチャンネルは `channels:join` を付与するか手動招待。プライベートチャンネルはSlack上で対象チャンネルにBot/ユーザーを招待する。 |
| `restricted_action` | ワークスペースの権限設定で「チャンネルからユーザーを削除できる人」が管理者・オーナーのみ等に制限されている（Bot Tokenは管理者扱いされない） | **管理者権限の User Token (`xoxp-...`)** に切り替えるか、Slackの「管理 > ワークスペースの設定 > 権限 > チャンネル管理」を確認する。 |
| `user_is_restricted` | 対象がシングルチャンネルゲスト（1チャンネルのみ所属可能）で別チャンネルに参加済み、またはゲスト招待権限が制限されている | 対象ユーザーをマルチチャンネルゲストへ変更するか、管理者権限の User Token (`xoxp-...`) とゲスト権限設定を確認する。 |
| `missing_scope` | スコープ不足、またはスコープ追加後の再インストール未実施 | 必要スコープを追加後、**Reinstall to Workspace** を実行し、発行された最新トークンを設定する。 |

## 起動オプション

```
py app.py --host 127.0.0.1 --port 8080 --config .\config.json --open
```

## テスト実行

```
py -m unittest discover -s tests -v
```
