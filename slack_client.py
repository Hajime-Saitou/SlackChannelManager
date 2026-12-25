# SlackChannelManager/slack_client.py
# Copyright 2026, Hajime Saito. All rights reserved.
# MIT License. See LICENSE file in the project root for full license information.
# https://github.com/Hajime-Saitou/SlackChannelManager

"""Slack Web API クライアント & デモモードバックエンド."""
from __future__ import annotations

import copy
import datetime as dt
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from config_loader import BASE_DIR, DEFAULT_DEMO_DATA_PATH, ConfigStore, resolve_token

try:
    from slack_sdk import WebClient as SlackWebClient
    from slack_sdk.errors import SlackApiError

    HAS_SLACK_SDK = True
except ImportError:  # pragma: no cover - 標準ライブラリフォールバック用
    SlackWebClient = None  # type: ignore[assignment]
    SlackApiError = None  # type: ignore[assignment]
    HAS_SLACK_SDK = False

ERROR_MESSAGES_JA: Dict[str, str] = {
    "invalid_auth": "トークンが無効です。設定を確認してください。",
    "not_authed": "認証トークンが設定されていません。",
    "account_inactive": "トークンに紐づくアカウントが無効化されています。",
    "token_revoked": "トークンが失効しています。再発行してください。",
    "missing_scope": "トークンに必要なOAuthスコープが不足しています。スコープ追加後は「Reinstall to Workspace」を実行してください。",
    "not_in_channel": "操作元のBotまたはユーザーが対象チャンネルに参加していないため操作できません。パブリックチャンネルは channels:join を付与するか、対象チャンネルへ招待してください。",
    "channel_not_found": "対象チャンネルが見つかりません。",
    "user_not_found": "対象ユーザーが見つかりません。",
    "already_in_channel": "ユーザーは既にこのチャンネルに参加しています。",
    "cant_invite_self": "自分自身をチャンネルに招待することはできません。",
    "cant_invite": "このユーザーはチャンネルに招待できません（権限またはゲスト設定を確認してください）。",
    "cant_kick_self": "自分自身をチャンネルから削除することはできません。",
    "cant_kick_from_general": "デフォルトチャンネル（#general）からユーザーを削除することはできません。",
    "is_archived": "アーカイブ済みチャンネルのため変更できません。",
    "restricted_action": "ワークスペースの権限設定によりこの操作は制限されています。Bot Token（xoxb-）は作成者が管理者でも一般扱いとなるため、管理者権限のUser Token（xoxp-）の利用またはワークスペースのチャンネル管理権限設定を確認してください。",
    "user_is_restricted": "ゲストユーザー権限の制限により招待できません。対象がシングルチャンネルゲスト（別チャンネル所属済み）でないか、ゲスト招待権限が制限されていないか確認してください。",
    "method_not_supported_for_channel_type": "このチャンネル種別ではサポートされていない操作です。",
    "ratelimited": "Slack APIのレート制限に達しました。少し待ってから再試行してください。",
    "internal_error": "Slack側で一時的な内部エラーが発生しました。",
}


class SlackManagerError(Exception):
    """Slack操作時の共通エラー."""

    def __init__(
        self,
        message: str,
        code: str = "unknown_error",
        status: int = 400,
        detail: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.detail = detail


def format_slack_error(code: str, extra: str = "") -> str:
    base = ERROR_MESSAGES_JA.get(code, f"Slack APIエラー: {code}")
    if extra and code == "missing_scope":
        return f"{base}（必要スコープ: {extra}）"
    if extra and code not in ERROR_MESSAGES_JA:
        return f"{base} ({extra})"
    return base


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


class DemoBackend:
    """demo_data.json を使ってローカル動作するデモ用バックエンド."""

    def __init__(self, data_path: Optional[Path] = None) -> None:
        self.data_path = Path(data_path) if data_path else DEFAULT_DEMO_DATA_PATH
        self._lock = threading.RLock()
        self._initial_data: Dict[str, Any] = self._load_initial()
        self._state: Dict[str, Any] = copy.deepcopy(self._initial_data)

    def _load_initial(self) -> Dict[str, Any]:
        if not self.data_path.exists():
            return {"workspaces": {}}
        with self.data_path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict) or not isinstance(raw.get("workspaces"), dict):
            return {"workspaces": {}}
        return raw

    def _get_or_init_workspace(self, workspace_id: str, display_name: str) -> Dict[str, Any]:
        workspaces = self._state.setdefault("workspaces", {})
        if workspace_id not in workspaces:
            workspaces[workspace_id] = {
                "team_name": display_name,
                "team_id": f"T-{workspace_id.upper()[:8]}",
                "channels": [
                    {
                        "id": "CDEMO001",
                        "name": "general",
                        "is_private": False,
                        "is_archived": False,
                        "topic": "デモ用総合チャンネル",
                        "purpose": "追加・削除を試せるサンプルチャンネル",
                        "members": ["UDEMO01", "UDEMO02"],
                    },
                    {
                        "id": "CDEMO002",
                        "name": "random",
                        "is_private": False,
                        "is_archived": False,
                        "topic": "雑談",
                        "purpose": "サンプル雑談チャンネル",
                        "members": ["UDEMO01"],
                    },
                ],
                "users": [
                    {
                        "id": "UDEMO01",
                        "name": "alice",
                        "real_name": "サンプル 太郎",
                        "display_name": "taro",
                        "email": "taro@example.com",
                        "title": "マネージャー",
                        "is_admin": True,
                        "is_bot": False,
                        "deleted": False,
                    },
                    {
                        "id": "UDEMO02",
                        "name": "bob",
                        "real_name": "サンプル 花子",
                        "display_name": "hanako",
                        "email": "hanako@example.com",
                        "title": "エンジニア",
                        "is_admin": False,
                        "is_bot": False,
                        "deleted": False,
                    },
                ],
            }
        return workspaces[workspace_id]

    def reset_workspace(self, workspace_id: str) -> None:
        with self._lock:
            self._initial_data = self._load_initial()
            initial_ws = self._initial_data.get("workspaces", {}).get(workspace_id)
            if initial_ws is not None:
                self._state.setdefault("workspaces", {})[workspace_id] = copy.deepcopy(initial_ws)
            else:
                self._state.setdefault("workspaces", {}).pop(workspace_id, None)

    def test_auth(self, workspace: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            data = self._get_or_init_workspace(workspace["id"], workspace["name"])
            return {
                "ok": True,
                "mode": "demo",
                "team": data.get("team_name", workspace["name"]),
                "team_id": data.get("team_id", "T0DEMO"),
                "user": "demo-admin",
                "user_id": "UDEMOADMIN",
                "message": "デモモードで正常に接続されています。",
            }

    def fetch_snapshot(self, workspace: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            data = self._get_or_init_workspace(workspace["id"], workspace["name"])
            channels = []
            for ch in data.get("channels", []):
                members = list(ch.get("members", []))
                channels.append(
                    {
                        "id": ch["id"],
                        "name": ch["name"],
                        "is_private": bool(ch.get("is_private", False)),
                        "is_archived": bool(ch.get("is_archived", False)),
                        "is_ext_shared": bool(ch.get("is_ext_shared", False)),
                        "is_pending_ext_shared": bool(ch.get("is_pending_ext_shared", False)),
                        "is_shared": bool(ch.get("is_shared", False)),
                        "shared_team_ids": list(ch.get("shared_team_ids") or []),
                        "pending_shared": list(ch.get("pending_shared") or []),
                        "topic": str(ch.get("topic", "")),
                        "purpose": str(ch.get("purpose", "")),
                        "num_members": len(members),
                        "members": members,
                        "members_accessible": True,
                        "members_error": "",
                    }
                )
            channels.sort(key=lambda c: (c["is_archived"], c["name"].lower()))

            users = []
            for u in data.get("users", []):
                users.append(
                    {
                        "id": u["id"],
                        "name": u.get("name", ""),
                        "real_name": u.get("real_name") or u.get("name", ""),
                        "display_name": u.get("display_name", ""),
                        "email": u.get("email", ""),
                        "title": u.get("title", ""),
                        "avatar": "",
                        "is_admin": bool(u.get("is_admin", False)),
                        "is_bot": bool(u.get("is_bot", False)),
                        "is_guest": bool(u.get("is_guest", False) or u.get("is_single_channel_guest", False)),
                        "is_single_channel_guest": bool(u.get("is_single_channel_guest", False)),
                        "deleted": bool(u.get("deleted", False)),
                        "is_external": bool(u.get("is_external", False)),
                        "is_external_unverified": bool(u.get("is_external_unverified", False)),
                        "profile_unavailable": bool(u.get("profile_unavailable", False)),
                    }
                )
            users.sort(key=lambda u: (u["deleted"], u["is_bot"], (u["real_name"] or u["name"]).lower()))

            return {
                "workspace_id": workspace["id"],
                "workspace_name": workspace["name"],
                "mode": "demo",
                "sdk": "demo",
                "team_name": data.get("team_name", workspace["name"]),
                "fetched_at": _utc_now_iso(),
                "channels": channels,
                "users": users,
                "warnings": [],
            }

    def add_member(self, workspace: Dict[str, Any], channel_id: str, user_id: str) -> Dict[str, Any]:
        with self._lock:
            data = self._get_or_init_workspace(workspace["id"], workspace["name"])
            channel = next((c for c in data["channels"] if c["id"] == channel_id), None)
            if channel is None:
                return {"ok": False, "error_code": "channel_not_found", "error": format_slack_error("channel_not_found")}
            if channel.get("is_archived"):
                return {"ok": False, "error_code": "is_archived", "error": format_slack_error("is_archived")}
            user = next((u for u in data["users"] if u["id"] == user_id), None)
            if user is None:
                return {"ok": False, "error_code": "user_not_found", "error": format_slack_error("user_not_found")}
            if user_id in channel["members"]:
                return {"ok": False, "error_code": "already_in_channel", "error": format_slack_error("already_in_channel")}
            channel["members"].append(user_id)
            return {"ok": True, "error_code": "", "error": ""}

    def remove_member(self, workspace: Dict[str, Any], channel_id: str, user_id: str) -> Dict[str, Any]:
        with self._lock:
            data = self._get_or_init_workspace(workspace["id"], workspace["name"])
            channel = next((c for c in data["channels"] if c["id"] == channel_id), None)
            if channel is None:
                return {"ok": False, "error_code": "channel_not_found", "error": format_slack_error("channel_not_found")}
            if channel.get("is_archived"):
                return {"ok": False, "error_code": "is_archived", "error": format_slack_error("is_archived")}
            if channel.get("name") == "general":
                return {
                    "ok": False,
                    "error_code": "cant_kick_from_general",
                    "error": format_slack_error("cant_kick_from_general"),
                }
            if user_id not in channel["members"]:
                return {"ok": False, "error_code": "not_in_channel", "error": "ユーザーはこのチャンネルに参加していません。"}
            channel["members"].remove(user_id)
            return {"ok": True, "error_code": "", "error": ""}


class SlackApiClient:
    """単一トークンに対するSlack Web API呼び出しラッパー.

    slack_sdk が利用可能であれば使用し、なければPython標準ライブラリ urllib で動作する。
    """

    BASE_URL = "https://slack.com/api/"

    def __init__(self, token: str, timeout: int = 15) -> None:
        self.token = token
        self.timeout = timeout
        self._sdk_client = (
            SlackWebClient(token=token, timeout=timeout) if HAS_SLACK_SDK else None
        )

    @property
    def backend_name(self) -> str:
        return "slack_sdk" if self._sdk_client is not None else "urllib"

    @property
    def token_type(self) -> str:
        if self.token.startswith("xoxb-"):
            return "bot"
        if self.token.startswith("xoxp-"):
            return "user"
        return "unknown"

    def call(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        http_method: str = "GET",
    ) -> Dict[str, Any]:
        params = {k: v for k, v in (params or {}).items() if v is not None}
        for attempt in range(3):
            try:
                if self._sdk_client is not None:
                    if http_method.upper() == "POST":
                        resp = self._sdk_client.api_call(method, json=params)
                    else:
                        resp = self._sdk_client.api_call(method, http_verb="GET", params=params)
                    data = dict(resp.data) if hasattr(resp, "data") else dict(resp)
                    if not data.get("ok"):
                        code = str(data.get("error", "unknown_error"))
                        needed = str(data.get("needed", ""))
                        raise SlackManagerError(format_slack_error(code, needed), code=code, status=400, detail=needed)
                    return data
                return self._call_urllib(method, params, http_method)
            except Exception as exc:
                if HAS_SLACK_SDK and SlackApiError is not None and isinstance(exc, SlackApiError):
                    resp_obj = exc.response
                    status_code = getattr(resp_obj, "status_code", 400)
                    headers = getattr(resp_obj, "headers", {}) or {}
                    data = getattr(resp_obj, "data", {}) or {}
                    code = str(data.get("error", "unknown_error"))
                    needed = str(data.get("needed", ""))
                    if status_code == 429 or code == "ratelimited":
                        retry_after = float(headers.get("Retry-After", 1.5))
                        if attempt < 2:
                            time.sleep(min(retry_after, 10.0))
                            continue
                    raise SlackManagerError(
                        format_slack_error(code, needed),
                        code=code,
                        status=429 if status_code == 429 else 400,
                        detail=needed,
                    ) from exc
                if isinstance(exc, SlackManagerError):
                    if exc.code == "ratelimited" and attempt < 2:
                        time.sleep(min(float(exc.detail or 1.5), 10.0))
                        continue
                    raise
                raise SlackManagerError(
                    f"Slack APIへの通信に失敗しました: {exc}",
                    code="network_error",
                    status=502,
                ) from exc
        raise SlackManagerError(format_slack_error("ratelimited"), code="ratelimited", status=429)

    def _call_urllib(
        self, method: str, params: Dict[str, Any], http_method: str
    ) -> Dict[str, Any]:
        url = f"{self.BASE_URL}{method}"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "User-Agent": "SlackChannelManager/1.0",
        }
        body: Optional[bytes] = None
        if http_method.upper() == "POST":
            headers["Content-Type"] = "application/json; charset=utf-8"
            body = json.dumps(params).encode("utf-8")
        elif params:
            url = f"{url}?{urllib.parse.urlencode(params)}"

        req = urllib.request.Request(url, data=body, headers=headers, method=http_method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                retry_after = exc.headers.get("Retry-After", "1.5")
                raise SlackManagerError(
                    format_slack_error("ratelimited"),
                    code="ratelimited",
                    status=429,
                    detail=str(retry_after),
                ) from exc
            raise SlackManagerError(
                f"Slack API HTTPエラー ({exc.code}): {exc.reason}",
                code="http_error",
                status=exc.code,
            ) from exc

        if not data.get("ok"):
            code = str(data.get("error", "unknown_error"))
            needed = str(data.get("needed", ""))
            raise SlackManagerError(
                format_slack_error(code, needed),
                code=code,
                status=400,
                detail=needed,
            )
        return data

    def paginate(
        self,
        method: str,
        items_key: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        collected: List[Any] = []
        cursor = ""
        base_params = dict(params or {})
        base_params.setdefault("limit", 200)
        for _ in range(100):  # 無限ループ防止
            if cursor:
                base_params["cursor"] = cursor
            else:
                base_params.pop("cursor", None)
            data = self.call(method, base_params, http_method="GET")
            collected.extend(data.get(items_key, []))
            cursor = (data.get("response_metadata") or {}).get("next_cursor", "") or ""
            if not cursor:
                break
        return collected


class AuditLogger:
    """操作履歴ログをメモリとJSONファイルに記録する."""

    def __init__(self, max_memory: int = 300) -> None:
        self._lock = threading.RLock()
        self._max_memory = max_memory
        self._entries: List[Dict[str, Any]] = []
        self._loaded_path: Optional[Path] = None

    def _resolve_path(self, rel_or_abs: str) -> Optional[Path]:
        if not rel_or_abs:
            return None
        path = Path(rel_or_abs)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path

    def _ensure_loaded(self, path: Optional[Path]) -> None:
        if path is None or self._loaded_path == path:
            return
        self._loaded_path = path
        if not path.exists():
            self._entries = []
            return
        try:
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                self._entries = data[-self._max_memory :]
        except (OSError, json.JSONDecodeError):
            self._entries = []

    def record(self, log_path_setting: str, entry: Dict[str, Any]) -> Dict[str, Any]:
        record = {"timestamp": _utc_now_iso(), **entry}
        path = self._resolve_path(log_path_setting)
        with self._lock:
            self._ensure_loaded(path)
            self._entries.append(record)
            if len(self._entries) > self._max_memory:
                self._entries = self._entries[-self._max_memory :]
            if path is not None:
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with path.open("w", encoding="utf-8") as fh:
                        json.dump(self._entries, fh, ensure_ascii=False, indent=2)
                except OSError:
                    pass
        return record

    def list_entries(self, log_path_setting: str, workspace_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        path = self._resolve_path(log_path_setting)
        with self._lock:
            self._ensure_loaded(path)
            items = list(self._entries)
        if workspace_id:
            items = [e for e in items if e.get("workspace_id") == workspace_id]
        items.reverse()
        return items[:limit]


class WorkspaceService:
    """ワークスペース切替・キャッシュ・ユーザー操作を統合管理するサービス."""

    def __init__(self, config_store: ConfigStore, demo_data_path: Optional[Path] = None) -> None:
        self.config_store = config_store
        self.demo_backend = DemoBackend(demo_data_path)
        self.audit = AuditLogger()
        self._cache_lock = threading.RLock()
        self._snapshots: Dict[str, Dict[str, Any]] = {}

    def _require_workspace(self, workspace_id: str) -> Dict[str, Any]:
        ws = self.config_store.get_workspace(workspace_id)
        if ws is None:
            raise SlackManagerError(
                f"ワークスペース '{workspace_id}' が設定ファイルに見つかりません。",
                code="workspace_not_found",
                status=404,
            )
        return ws

    def _make_slack_client(self, ws: Dict[str, Any]) -> SlackApiClient:
        token, env_name = resolve_token(ws.get("token", ""))
        if not token:
            if env_name:
                raise SlackManagerError(
                    f"環境変数 '{env_name}' が設定されていないか空です。",
                    code="not_authed",
                    status=400,
                )
            raise SlackManagerError(
                f"ワークスペース '{ws['name']}' のSlackトークンが設定されていません。",
                code="not_authed",
                status=400,
            )
        defaults = self.config_store.get_defaults()
        return SlackApiClient(token=token, timeout=int(defaults.get("request_timeout_sec", 15)))

    def invalidate_cache(self, workspace_id: Optional[str] = None) -> None:
        with self._cache_lock:
            if workspace_id:
                self._snapshots.pop(workspace_id, None)
            else:
                self._snapshots.clear()

    def test_workspace(self, workspace_id: str) -> Dict[str, Any]:
        ws = self._require_workspace(workspace_id)
        if ws["mode"] == "demo":
            return self.demo_backend.test_auth(ws)
        client = self._make_slack_client(ws)
        data = client.call("auth.test", http_method="POST")
        return {
            "ok": True,
            "mode": "slack",
            "sdk": client.backend_name,
            "token_type": client.token_type,
            "team": data.get("team", ""),
            "team_id": data.get("team_id", ""),
            "user": data.get("user", ""),
            "user_id": data.get("user_id", ""),
            "url": data.get("url", ""),
            "message": f"Slackワークスペース「{data.get('team', '')}」に接続成功しました（トークン種別: {client.token_type}）。",
        }

    def get_snapshot(self, workspace_id: str, force_refresh: bool = False) -> Dict[str, Any]:
        ws = self._require_workspace(workspace_id)
        if ws["mode"] == "demo":
            return self.demo_backend.fetch_snapshot(ws)

        if not force_refresh:
            with self._cache_lock:
                cached = self._snapshots.get(workspace_id)
                if cached is not None:
                    return copy.deepcopy(cached)

        snapshot = self._fetch_slack_snapshot(ws)
        with self._cache_lock:
            self._snapshots[workspace_id] = copy.deepcopy(snapshot)
        return snapshot

    def _fetch_slack_snapshot(self, ws: Dict[str, Any]) -> Dict[str, Any]:
        client = self._make_slack_client(ws)
        defaults = self.config_store.get_defaults()
        warnings: List[str] = []

        auth = client.call("auth.test", http_method="POST")
        team_name = auth.get("team") or ws["name"]
        if client.token_type == "bot":
            warnings.append(
                "Bot Token（xoxb-）で接続中です。作成者が管理者でもBotは一般扱いとなるため、ワークスペース設定によりユーザー削除が restricted_action、ゲスト招待が user_is_restricted で拒否されることがあります。その場合は管理者権限の User Token（xoxp-）をご利用ください。"
            )

        # プライベートチャンネル権限がない場合はパブリックのみにフォールバック
        include_private = bool(defaults.get("include_private_channels", True))
        types = "public_channel,private_channel" if include_private else "public_channel"
        try:
            raw_channels = client.paginate(
                "conversations.list",
                "channels",
                {"types": types, "exclude_archived": "false"},
            )
        except SlackManagerError as exc:
            if include_private and exc.code == "missing_scope":
                warnings.append(
                    "private_channel（groups:read）スコープが不足しているため、パブリックチャンネルのみ表示しています。"
                )
                raw_channels = client.paginate(
                    "conversations.list",
                    "channels",
                    {"types": "public_channel", "exclude_archived": "false"},
                )
            else:
                raise

        raw_users = client.paginate("users.list", "members", {})

        def fetch_members(ch: Dict[str, Any]) -> Tuple[str, List[str], bool, str]:
            ch_id = ch["id"]
            try:
                members = client.paginate("conversations.members", "members", {"channel": ch_id})
                return ch_id, members, True, ""
            except SlackManagerError as exc:
                return ch_id, [], False, exc.message

        members_map: Dict[str, Tuple[List[str], bool, str]] = {}
        active_channels = [c for c in raw_channels if not c.get("is_archived", False)]
        archived_channels = [c for c in raw_channels if c.get("is_archived", False)]

        # ユーザー取得は非アーカイブチャンネルを並列実行（アーカイブは必要に応じて）
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(fetch_members, ch) for ch in active_channels]
            for fut in as_completed(futures):
                ch_id, mems, ok, err = fut.result()
                members_map[ch_id] = (mems, ok, err)

        for ch in archived_channels:
            ch_id = ch["id"]
            members_map[ch_id] = ([], False, "アーカイブ済みチャンネルのためユーザー一覧は未取得です。")

        inaccessible_count = 0
        channels: List[Dict[str, Any]] = []
        for ch in raw_channels:
            ch_id = ch["id"]
            mems, ok, err = members_map.get(ch_id, ([], False, ""))
            if not ok and not ch.get("is_archived", False):
                inaccessible_count += 1
            channels.append(
                {
                    "id": ch_id,
                    "name": ch.get("name", ch_id),
                    "is_private": bool(ch.get("is_private", False)),
                    "is_archived": bool(ch.get("is_archived", False)),
                    "is_ext_shared": bool(ch.get("is_ext_shared", False)),
                    "is_pending_ext_shared": bool(ch.get("is_pending_ext_shared", False)),
                    "is_shared": bool(ch.get("is_shared", False)),
                    "shared_team_ids": list(ch.get("shared_team_ids") or []),
                    "pending_shared": list(ch.get("pending_shared") or []),
                    "topic": str((ch.get("topic") or {}).get("value", "")),
                    "purpose": str((ch.get("purpose") or {}).get("value", "")),
                    "num_members": len(mems) if ok else int(ch.get("num_members", 0)),
                    "members": mems,
                    "members_accessible": ok,
                    "members_error": err,
                }
            )
        channels.sort(key=lambda c: (c["is_archived"], c["name"].lower()))

        if inaccessible_count:
            warnings.append(
                f"{inaccessible_count}件のチャンネルでユーザー一覧を取得できませんでした（Botがチャンネル未参加、または権限不足の可能性があります）。"
            )

        own_team_id = str(auth.get("team_id") or "")

        def normalize_user(
            user: Dict[str, Any], external_candidate: bool = False
        ) -> Dict[str, Any]:
            profile = user.get("profile") or {}
            user_team_id = str(user.get("team_id") or "")
            return {
                "id": str(user["id"]),
                "name": str(user.get("name", "")),
                "real_name": str(
                    user.get("real_name")
                    or profile.get("real_name")
                    or user.get("name")
                    or user["id"]
                ),
                "display_name": str(profile.get("display_name") or ""),
                "email": str(profile.get("email") or ""),
                "title": str(profile.get("title") or ""),
                "avatar": str(profile.get("image_48") or profile.get("image_32") or ""),
                "is_admin": bool(
                    user.get("is_admin")
                    or user.get("is_owner")
                    or user.get("is_primary_owner")
                ),
                "is_bot": bool(user.get("is_bot") or user.get("is_app_user")),
                "is_guest": bool(
                    user.get("is_restricted") or user.get("is_ultra_restricted")
                ),
                "is_single_channel_guest": bool(user.get("is_ultra_restricted")),
                "deleted": bool(user.get("deleted")),
                "is_external": bool(
                    own_team_id and user_team_id and user_team_id != own_team_id
                ),
                "is_external_unverified": bool(
                    external_candidate and (not own_team_id or not user_team_id)
                ),
                "profile_unavailable": False,
            }

        connect_member_ids = {
            user_id
            for channel in raw_channels
            if channel.get("is_ext_shared")
            for user_id in members_map.get(channel["id"], ([], False, ""))[0]
        }
        users_by_id = {
            str(user["id"]): normalize_user(
                user, external_candidate=str(user["id"]) in connect_member_ids
            )
            for user in raw_users
            if user.get("id") and user.get("id") != "USLACKBOT"
        }

        def unavailable_connect_user(user_id: str) -> Dict[str, Any]:
            return {
                "id": user_id,
                "name": user_id,
                "real_name": user_id,
                "display_name": "",
                "email": "",
                "title": "",
                "avatar": "",
                "is_admin": False,
                "is_bot": False,
                "is_guest": False,
                "is_single_channel_guest": False,
                "deleted": False,
                "is_external": False,
                "is_external_unverified": True,
                "profile_unavailable": True,
            }

        profile_failures = 0
        for user_id in sorted(connect_member_ids - users_by_id.keys()):
            try:
                response = client.call("users.info", {"user": user_id})
            except SlackManagerError:
                profile_failures += 1
                users_by_id[user_id] = unavailable_connect_user(user_id)
            else:
                user = response.get("user")
                if user and str(user.get("id", "")) == user_id:
                    users_by_id[user_id] = normalize_user(user, external_candidate=True)
                else:
                    profile_failures += 1
                    users_by_id[user_id] = unavailable_connect_user(user_id)

        if profile_failures:
            warnings.append(
                f"Slack Connect参加者 {profile_failures} 人のプロフィールを取得できませんでした。"
            )

        users = list(users_by_id.values())
        users.sort(key=lambda u: (u["deleted"], u["is_bot"], u["real_name"].lower()))

        return {
            "workspace_id": ws["id"],
            "workspace_name": ws["name"],
            "mode": "slack",
            "sdk": client.backend_name,
            "token_type": client.token_type,
            "team_name": team_name,
            "fetched_at": _utc_now_iso(),
            "channels": channels,
            "users": users,
            "warnings": warnings,
        }

    def _apply_membership_change(
        self,
        workspace_id: str,
        action: str,
        channel_id: str,
        user_ids: List[str],
        op_fn: Callable[[Dict[str, Any], str, str], Dict[str, Any]],
    ) -> Dict[str, Any]:
        ws = self._require_workspace(workspace_id)
        unique_users = [uid for uid in dict.fromkeys(str(u).strip() for u in user_ids) if uid]
        if not channel_id or not unique_users:
            raise SlackManagerError("チャンネルIDと対象ユーザーを指定してください。", code="invalid_arguments", status=400)

        results: List[Dict[str, Any]] = []
        succeeded: List[str] = []
        failed: List[Dict[str, Any]] = []

        for uid in unique_users:
            res = op_fn(ws, channel_id, uid)
            item = {"channel_id": channel_id, "user_id": uid, **res}
            results.append(item)
            if res.get("ok"):
                succeeded.append(uid)
            else:
                failed.append(item)

        self._update_cache_channel_members(workspace_id, channel_id, action, succeeded)
        log_path = self.config_store.get_defaults().get("audit_log_path", "")
        channel_name, user_names = self._lookup_names(workspace_id, channel_id, unique_users)

        for item in results:
            uid = item["user_id"]
            self.audit.record(
                log_path,
                {
                    "workspace_id": workspace_id,
                    "workspace_name": ws["name"],
                    "mode": ws["mode"],
                    "action": action,
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "user_id": uid,
                    "user_name": user_names.get(uid, uid),
                    "ok": bool(item.get("ok")),
                    "error": str(item.get("error", "")),
                    "error_code": str(item.get("error_code", "")),
                },
            )

        return {
            "ok": len(failed) == 0,
            "action": action,
            "channel_id": channel_id,
            "succeeded": succeeded,
            "failed": failed,
            "results": results,
        }

    def _update_cache_channel_members(
        self, workspace_id: str, channel_id: str, action: str, user_ids: List[str]
    ) -> None:
        if not user_ids:
            return
        with self._cache_lock:
            snap = self._snapshots.get(workspace_id)
            if not snap:
                return
            channel = next((c for c in snap["channels"] if c["id"] == channel_id), None)
            if not channel:
                return
            mem_set = set(channel["members"])
            if action == "add":
                mem_set.update(user_ids)
            elif action == "remove":
                mem_set.difference_update(user_ids)
            channel["members"] = sorted(mem_set)
            if channel.get("members_accessible"):
                channel["num_members"] = len(channel["members"])

    def _lookup_names(
        self, workspace_id: str, channel_id: str, user_ids: List[str]
    ) -> Tuple[str, Dict[str, str]]:
        ws = self.config_store.get_workspace(workspace_id)
        snap: Optional[Dict[str, Any]] = None
        if ws and ws["mode"] == "demo":
            snap = self.demo_backend.fetch_snapshot(ws)
        else:
            with self._cache_lock:
                snap = self._snapshots.get(workspace_id)
        if not snap:
            return channel_id, {uid: uid for uid in user_ids}
        ch = next((c for c in snap["channels"] if c["id"] == channel_id), None)
        ch_name = ch["name"] if ch else channel_id
        user_map = {u["id"]: u["real_name"] or u["name"] for u in snap["users"]}
        return ch_name, {uid: user_map.get(uid, uid) for uid in user_ids}

    def _is_private_channel_cached(self, workspace_id: str, channel_id: str) -> Optional[bool]:
        with self._cache_lock:
            snap = self._snapshots.get(workspace_id)
            if not snap:
                return None
            ch = next((c for c in snap["channels"] if c["id"] == channel_id), None)
            if ch is None:
                return None
            return bool(ch.get("is_private", False))

    def _call_with_public_join_retry(
        self,
        client: SlackApiClient,
        workspace_id: str,
        method: str,
        channel_id: str,
        params: Dict[str, Any],
    ) -> Dict[str, Any]:
        """not_in_channel 時にパブリックチャンネルであれば conversations.join を試みて再試行する."""
        try:
            client.call(method, params, http_method="POST")
            return {"ok": True, "error_code": "", "error": ""}
        except SlackManagerError as exc:
            if exc.code != "not_in_channel":
                return {"ok": False, "error_code": exc.code, "error": exc.message}
            is_private = self._is_private_channel_cached(workspace_id, channel_id)
            if is_private is True:
                return {
                    "ok": False,
                    "error_code": exc.code,
                    "error": "操作元のBotまたはユーザーが対象プライベートチャンネルに参加していないため操作できません。Slack上でチャンネルへ招待してください。",
                }
            # パブリックチャンネル（または種別未キャッシュ時）は自動参加を試みる
            try:
                client.call("conversations.join", {"channel": channel_id}, http_method="POST")
            except SlackManagerError as join_exc:
                hint = (
                    "channels:join スコープを付与して再インストールするか、"
                    if join_exc.code == "missing_scope"
                    else ""
                )
                return {
                    "ok": False,
                    "error_code": "not_in_channel",
                    "error": f"{exc.message}（自動参加も失敗: {hint}{join_exc.message}）",
                }
            try:
                client.call(method, params, http_method="POST")
                return {"ok": True, "error_code": "", "error": ""}
            except SlackManagerError as retry_exc:
                return {"ok": False, "error_code": retry_exc.code, "error": retry_exc.message}

    def add_members_to_channel(
        self, workspace_id: str, channel_id: str, user_ids: List[str]
    ) -> Dict[str, Any]:
        ws = self._require_workspace(workspace_id)
        if ws["mode"] == "demo":
            return self._apply_membership_change(
                workspace_id, "add", channel_id, user_ids, self.demo_backend.add_member
            )
        client = self._make_slack_client(ws)

        def slack_add(_ws: Dict[str, Any], ch_id: str, uid: str) -> Dict[str, Any]:
            return self._call_with_public_join_retry(
                client, workspace_id, "conversations.invite", ch_id, {"channel": ch_id, "users": uid}
            )

        return self._apply_membership_change(workspace_id, "add", channel_id, user_ids, slack_add)

    def remove_members_from_channel(
        self, workspace_id: str, channel_id: str, user_ids: List[str]
    ) -> Dict[str, Any]:
        ws = self._require_workspace(workspace_id)
        if ws["mode"] == "demo":
            return self._apply_membership_change(
                workspace_id, "remove", channel_id, user_ids, self.demo_backend.remove_member
            )
        client = self._make_slack_client(ws)

        def slack_remove(_ws: Dict[str, Any], ch_id: str, uid: str) -> Dict[str, Any]:
            return self._call_with_public_join_retry(
                client, workspace_id, "conversations.kick", ch_id, {"channel": ch_id, "user": uid}
            )

        return self._apply_membership_change(workspace_id, "remove", channel_id, user_ids, slack_remove)

    def update_user_channels(
        self,
        workspace_id: str,
        user_id: str,
        action: str,
        channel_ids: List[str],
    ) -> Dict[str, Any]:
        if action not in ("add", "remove"):
            raise SlackManagerError("action は 'add' または 'remove' を指定してください。", status=400)
        unique_channels = [cid for cid in dict.fromkeys(str(c).strip() for c in channel_ids) if cid]
        if not user_id or not unique_channels:
            raise SlackManagerError("ユーザーIDと対象チャンネルを指定してください。", status=400)

        succeeded: List[str] = []
        failed: List[Dict[str, Any]] = []
        results: List[Dict[str, Any]] = []

        for cid in unique_channels:
            if action == "add":
                res = self.add_members_to_channel(workspace_id, cid, [user_id])
            else:
                res = self.remove_members_from_channel(workspace_id, cid, [user_id])
            item = res["results"][0]
            results.append(item)
            if item["ok"]:
                succeeded.append(cid)
            else:
                failed.append(item)

        return {
            "ok": len(failed) == 0,
            "action": action,
            "user_id": user_id,
            "succeeded": succeeded,
            "failed": failed,
            "results": results,
        }

    def reset_demo(self, workspace_id: str) -> Dict[str, Any]:
        ws = self._require_workspace(workspace_id)
        if ws["mode"] != "demo":
            raise SlackManagerError("デモモードのワークスペースのみリセットできます。", status=400)
        self.demo_backend.reset_workspace(workspace_id)
        return self.demo_backend.fetch_snapshot(ws)

    def get_audit_logs(self, workspace_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        log_path = self.config_store.get_defaults().get("audit_log_path", "")
        return self.audit.list_entries(log_path, workspace_id=workspace_id, limit=limit)
