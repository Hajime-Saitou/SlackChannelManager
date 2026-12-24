# SlackChannelManager/config_loader.py
# Copyright 2026, Hajime Saito. All rights reserved.
# MIT License. See LICENSE file in the project root for full license information.
# https://github.com/Hajime-Saitou/SlackChannelManager

"""JSON設定ファイルの読み込み・検証・保存モジュール."""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.json"
DEFAULT_DEMO_DATA_PATH = BASE_DIR / "demo_data.json"

ENV_VAR_PATTERN = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")
WORKSPACE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MASK_MARKER = "••••"

DEFAULT_CONFIG: Dict[str, Any] = {
    "server": {
        "host": "127.0.0.1",
        "port": 8000,
        "open_browser": False,
    },
    "defaults": {
        "include_private_channels": True,
        "include_archived_channels": False,
        "include_bots": False,
        "include_deactivated": False,
        "request_timeout_sec": 15,
        "audit_log_path": "logs/audit_log.json",
    },
    "workspaces": [
        {
            "id": "demo-product",
            "name": "プロダクト開発 (デモ)",
            "mode": "demo",
            "token": "",
            "description": "ローカルで動作確認できるサンプルワークスペースです。",
        },
        {
            "id": "demo-corporate",
            "name": "コーポレート (デモ)",
            "mode": "demo",
            "token": "",
            "description": "ワークスペース切替を試すための2つ目のサンプルワークスペースです。",
        },
    ],
}


class ConfigError(ValueError):
    """設定ファイルの内容が不正な場合のエラー."""


def resolve_token(raw_token: str) -> Tuple[str, Optional[str]]:
    """設定内のトークン文字列を解決する.

    `${ENV_NAME}` 形式の場合は環境変数を参照して返す。
    戻り値: (解決後のトークン, 参照した環境変数名またはNone)
    """
    if not raw_token:
        return "", None
    token = raw_token.strip()
    match = ENV_VAR_PATTERN.match(token)
    if match:
        env_name = match.group(1)
        return os.environ.get(env_name, "").strip(), env_name
    return token, None


def mask_token(raw_token: str) -> str:
    """画面表示用にトークンをマスクする."""
    if not raw_token:
        return ""
    stripped = raw_token.strip()
    if ENV_VAR_PATTERN.match(stripped):
        return stripped
    if len(stripped) <= 10:
        return MASK_MARKER
    prefix = stripped[:5] if stripped.startswith("xox") else stripped[:3]
    suffix = stripped[-4:]
    return f"{prefix}{MASK_MARKER}{suffix}"


def _is_masked_token(value: str) -> bool:
    return MASK_MARKER in value


def _normalize_workspace(raw: Dict[str, Any], index: int) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError(f"workspaces[{index}] はオブジェクトで指定してください。")

    ws_id = str(raw.get("id", "")).strip()
    if not ws_id or not WORKSPACE_ID_PATTERN.match(ws_id):
        raise ConfigError(
            f"workspaces[{index}].id が不正です: '{ws_id}'（英数字・ハイフン・アンダースコア、1〜64文字）"
        )

    name = str(raw.get("name", "")).strip() or ws_id
    token = str(raw.get("token", "") or "").strip()
    mode = str(raw.get("mode", "") or "").strip().lower()
    if not mode:
        mode = "slack" if token else "demo"
    if mode not in ("slack", "demo"):
        raise ConfigError(
            f"workspaces[{index}].mode は 'slack' または 'demo' を指定してください: '{mode}'"
        )

    description = str(raw.get("description", "") or "").strip()
    return {
        "id": ws_id,
        "name": name,
        "mode": mode,
        "token": token,
        "description": description,
    }


def _normalize_config(raw: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError("設定JSONのルートはオブジェクトである必要があります。")

    server_raw = raw.get("server", {})
    if server_raw is None:
        server_raw = {}
    if not isinstance(server_raw, dict):
        raise ConfigError("server はオブジェクトで指定してください。")

    host = str(server_raw.get("host", "127.0.0.1")).strip() or "127.0.0.1"
    try:
        port = int(server_raw.get("port", 8000))
    except (TypeError, ValueError) as exc:
        raise ConfigError("server.port は整数で指定してください。") from exc
    if not (1 <= port <= 65535):
        raise ConfigError("server.port は 1〜65535 の範囲で指定してください。")

    defaults_raw = raw.get("defaults", {})
    if defaults_raw is None:
        defaults_raw = {}
    if not isinstance(defaults_raw, dict):
        raise ConfigError("defaults はオブジェクトで指定してください。")

    try:
        timeout_sec = int(defaults_raw.get("request_timeout_sec", 15))
    except (TypeError, ValueError) as exc:
        raise ConfigError("defaults.request_timeout_sec は整数で指定してください。") from exc
    timeout_sec = max(3, min(120, timeout_sec))

    workspaces_raw = raw.get("workspaces", [])
    if not isinstance(workspaces_raw, list):
        raise ConfigError("workspaces は配列で指定してください。")

    workspaces: List[Dict[str, Any]] = []
    seen_ids = set()
    for idx, ws_raw in enumerate(workspaces_raw):
        ws = _normalize_workspace(ws_raw, idx)
        if ws["id"] in seen_ids:
            raise ConfigError(f"ワークスペースIDが重複しています: '{ws['id']}'")
        seen_ids.add(ws["id"])
        workspaces.append(ws)

    return {
        "server": {
            "host": host,
            "port": port,
            "open_browser": bool(server_raw.get("open_browser", False)),
        },
        "defaults": {
            "include_private_channels": bool(defaults_raw.get("include_private_channels", True)),
            "include_archived_channels": bool(defaults_raw.get("include_archived_channels", False)),
            "include_bots": bool(defaults_raw.get("include_bots", False)),
            "include_deactivated": bool(defaults_raw.get("include_deactivated", False)),
            "request_timeout_sec": timeout_sec,
            "audit_log_path": str(defaults_raw.get("audit_log_path", "logs/audit_log.json") or "").strip(),
        },
        "workspaces": workspaces,
    }


def _workspace_to_public(ws: Dict[str, Any]) -> Dict[str, Any]:
    raw_token = ws.get("token", "")
    resolved, env_name = resolve_token(raw_token)
    mode = ws.get("mode", "demo")
    token_configured = bool(resolved) if mode == "slack" else True
    return {
        "id": ws["id"],
        "name": ws["name"],
        "mode": mode,
        "description": ws.get("description", ""),
        "token_masked": mask_token(raw_token),
        "token_env_var": env_name,
        "token_configured": token_configured,
    }


class ConfigStore:
    """スレッドセーフなJSON設定ストア."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        env_path = os.environ.get("SLACK_MANAGER_CONFIG", "").strip()
        if config_path is not None:
            self.path = Path(config_path)
        elif env_path:
            self.path = Path(env_path)
        else:
            self.path = DEFAULT_CONFIG_PATH
        self._lock = threading.RLock()
        self._config: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self._using_default_in_memory = False
        self.reload()

    def reload(self) -> Dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                self._config = copy.deepcopy(DEFAULT_CONFIG)
                self._using_default_in_memory = True
                return copy.deepcopy(self._config)
            try:
                with self.path.open("r", encoding="utf-8") as fh:
                    raw = json.load(fh)
            except json.JSONDecodeError as exc:
                raise ConfigError(
                    f"設定ファイル '{self.path.name}' のJSON構文が不正です: {exc}"
                ) from exc
            except OSError as exc:
                raise ConfigError(
                    f"設定ファイル '{self.path.name}' を読み込めません: {exc}"
                ) from exc

            self._config = _normalize_config(raw)
            self._using_default_in_memory = False
            return copy.deepcopy(self._config)

    def _write_atomic(self, data: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            prefix=".config_", suffix=".tmp", dir=str(self.path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.replace(tmp_name, self.path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def get_config(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._config)

    def get_defaults(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._config["defaults"])

    def get_server_settings(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._config["server"])

    def get_workspace(self, workspace_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            for ws in self._config["workspaces"]:
                if ws["id"] == workspace_id:
                    return copy.deepcopy(ws)
            return None

    def get_public_config(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "config_file": self.path.name,
                "config_exists": self.path.exists(),
                "using_default_demo": self._using_default_in_memory,
                "server": copy.deepcopy(self._config["server"]),
                "defaults": copy.deepcopy(self._config["defaults"]),
                "workspaces": [
                    _workspace_to_public(ws) for ws in self._config["workspaces"]
                ],
            }

    def update_defaults(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            candidate = copy.deepcopy(self._config)
            allowed = (
                "include_private_channels",
                "include_archived_channels",
                "include_bots",
                "include_deactivated",
                "request_timeout_sec",
            )
            for key in allowed:
                if key in updates:
                    candidate["defaults"][key] = updates[key]
            normalized = _normalize_config(candidate)
            self._write_atomic(normalized)
            self._config = normalized
            self._using_default_in_memory = False
            return copy.deepcopy(self._config["defaults"])

    def upsert_workspace(
        self, payload: Dict[str, Any], original_id: Optional[str] = None
    ) -> Dict[str, Any]:
        with self._lock:
            candidate = copy.deepcopy(self._config)
            workspaces: List[Dict[str, Any]] = candidate["workspaces"]

            target_index: Optional[int] = None
            lookup_id = (original_id or payload.get("id") or "").strip()
            for idx, ws in enumerate(workspaces):
                if ws["id"] == lookup_id:
                    target_index = idx
                    break

            raw_token = str(payload.get("token", "") or "").strip()
            if target_index is not None:
                existing = workspaces[target_index]
                # マスク値または空欄のまま編集された場合は既存トークンを維持する
                if payload.get("clear_token"):
                    final_token = ""
                elif not raw_token or _is_masked_token(raw_token):
                    final_token = existing.get("token", "")
                else:
                    final_token = raw_token
            else:
                final_token = "" if _is_masked_token(raw_token) else raw_token

            new_ws = {
                "id": payload.get("id", ""),
                "name": payload.get("name", ""),
                "mode": payload.get("mode", ""),
                "token": final_token,
                "description": payload.get("description", ""),
            }

            if target_index is not None:
                workspaces[target_index] = new_ws
            else:
                workspaces.append(new_ws)

            normalized = _normalize_config(candidate)
            self._write_atomic(normalized)
            self._config = normalized
            self._using_default_in_memory = False

            saved_id = str(new_ws["id"]).strip()
            saved = next(ws for ws in normalized["workspaces"] if ws["id"] == saved_id)
            return _workspace_to_public(saved)

    def delete_workspace(self, workspace_id: str) -> bool:
        with self._lock:
            candidate = copy.deepcopy(self._config)
            before = len(candidate["workspaces"])
            candidate["workspaces"] = [
                ws for ws in candidate["workspaces"] if ws["id"] != workspace_id
            ]
            if len(candidate["workspaces"]) == before:
                return False
            normalized = _normalize_config(candidate)
            self._write_atomic(normalized)
            self._config = normalized
            self._using_default_in_memory = False
            return True
