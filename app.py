# SlackChannelManager/app.py
# Copyright 2026, Hajime Saito. All rights reserved.
# MIT License. See LICENSE file in the project root for full license information.
# https://github.com/Hajime-Saitou/SlackChannelManager

"""Slackチャンネルユーザー管理Webアプリ - ローカルHTTPサーバー."""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config_loader import BASE_DIR, ConfigError, ConfigStore
from slack_client import HAS_SLACK_SDK, SlackManagerError, WorkspaceService

TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

MAX_REQUEST_BODY_BYTES = 1024 * 1024  # 1MB


def _parse_json_body(handler: BaseHTTPRequestHandler) -> Dict[str, Any]:
    raw_len = handler.headers.get("Content-Length", "0")
    try:
        length = int(raw_len)
    except ValueError as exc:
        raise SlackManagerError("不正な Content-Length です。", status=400) from exc
    if length < 0 or length > MAX_REQUEST_BODY_BYTES:
        raise SlackManagerError("リクエストサイズが大きすぎます。", status=413)
    if length == 0:
        return {}
    content_type = (handler.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise SlackManagerError(
            "Content-Type は application/json を指定してください。", status=415
        )
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SlackManagerError(f"JSONの解析に失敗しました: {exc}", status=400) from exc
    if not isinstance(data, dict):
        raise SlackManagerError("リクエストJSONはオブジェクト形式で指定してください。", status=400)
    return data


def _extract_id_list(body: Dict[str, Any], plural_key: str, singular_key: str) -> List[str]:
    if plural_key in body:
        val = body[plural_key]
        if not isinstance(val, list):
            raise SlackManagerError(f"{plural_key} は配列で指定してください。", status=400)
        return [str(x).strip() for x in val if str(x).strip()]
    if singular_key in body:
        val = str(body[singular_key] or "").strip()
        return [val] if val else []
    return []


class AppContext:
    """HTTPハンドラ間で共有するアプリケーションコンテキスト."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self.config_store = ConfigStore(config_path)
        self.service = WorkspaceService(self.config_store)


def make_handler(ctx: AppContext):
    """AppContext を束縛した RequestHandler クラスを生成する."""

    class ManagerRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
            # 静的アセット以外の簡潔なログを出力
            msg = fmt % args
            if "/static/" in msg and " 200 " in msg:
                return
            print(f"[HTTP] {self.address_string()} - {msg}")

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, file_path: Path, cache_control: str = "no-cache") -> None:
            if not file_path.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "ファイルが見つかりません。"})
                return
            data = file_path.read_bytes()
            content_type, _ = mimetypes.guess_type(str(file_path))
            if not content_type:
                content_type = "application/octet-stream"
            if content_type.startswith("text/") or content_type in (
                "application/javascript",
                "application/json",
            ):
                content_type = f"{content_type}; charset=utf-8"
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache_control)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _check_same_origin(self) -> bool:
            """CSRF対策: Originヘッダーがある場合はHostとの一致を確認する."""
            origin = self.headers.get("Origin")
            if not origin:
                return True
            host = (self.headers.get("Host") or "").strip().lower()
            parsed = urllib.parse.urlparse(origin)
            origin_host = (parsed.netloc or "").strip().lower()
            if not origin_host or not host:
                return False
            return origin_host == host

        def _dispatch(self, method: str) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            query = urllib.parse.parse_qs(parsed.query)

            try:
                if method == "GET":
                    if path == "/" or path == "/index.html":
                        self._send_file(TEMPLATES_DIR / "index.html")
                        return
                    if path.startswith("/static/"):
                        rel = path[len("/static/") :]
                        target = (STATIC_DIR / rel).resolve()
                        if not str(target).startswith(str(STATIC_DIR.resolve())):
                            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "アクセスが拒否されました。"})
                            return
                        self._send_file(target)
                        return
                    if path == "/favicon.ico":
                        self.send_response(HTTPStatus.NO_CONTENT)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return

                if method in ("POST", "PUT", "DELETE") and not self._check_same_origin():
                    self._send_json(
                        HTTPStatus.FORBIDDEN,
                        {"ok": False, "error": "不正なオリジンからのリクエストです。"},
                    )
                    return

                # ---- API ルーティング ----
                if path == "/api/config" and method == "GET":
                    cfg = ctx.config_store.get_public_config()
                    cfg["has_slack_sdk"] = HAS_SLACK_SDK
                    self._send_json(HTTPStatus.OK, {"ok": True, **cfg})
                    return

                if path == "/api/config/reload" and method == "POST":
                    ctx.config_store.reload()
                    ctx.service.invalidate_cache()
                    cfg = ctx.config_store.get_public_config()
                    cfg["has_slack_sdk"] = HAS_SLACK_SDK
                    self._send_json(HTTPStatus.OK, {"ok": True, **cfg})
                    return

                if path == "/api/config/defaults" and method == "PUT":
                    body = _parse_json_body(self)
                    defaults = ctx.config_store.update_defaults(body)
                    self._send_json(HTTPStatus.OK, {"ok": True, "defaults": defaults})
                    return

                if path == "/api/audit" and method == "GET":
                    ws_id = (query.get("workspace_id") or [None])[0]
                    try:
                        limit = int((query.get("limit") or ["100"])[0])
                    except ValueError:
                        limit = 100
                    limit = max(1, min(300, limit))
                    entries = ctx.service.get_audit_logs(workspace_id=ws_id, limit=limit)
                    self._send_json(HTTPStatus.OK, {"ok": True, "entries": entries})
                    return

                if path == "/api/workspaces" and method == "POST":
                    body = _parse_json_body(self)
                    ws = ctx.config_store.upsert_workspace(body)
                    ctx.service.invalidate_cache(ws["id"])
                    self._send_json(HTTPStatus.CREATED, {"ok": True, "workspace": ws})
                    return

                m = self._match_route(
                    path,
                    [
                        (r"^/api/workspaces/([^/]+)$", "workspace"),
                        (r"^/api/workspaces/([^/]+)/test$", "workspace_test"),
                        (r"^/api/workspaces/([^/]+)/data$", "workspace_data"),
                        (r"^/api/workspaces/([^/]+)/demo/reset$", "demo_reset"),
                        (r"^/api/workspaces/([^/]+)/channels/([^/]+)/members$", "channel_members"),
                        (r"^/api/workspaces/([^/]+)/users/([^/]+)/channels$", "user_channels"),
                    ],
                )
                if m is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"エンドポイントが見つかりません: {method} {path}"})
                    return

                route_name, groups = m
                if route_name == "workspace":
                    ws_id = groups[0]
                    if method == "PUT":
                        body = _parse_json_body(self)
                        ws = ctx.config_store.upsert_workspace(body, original_id=ws_id)
                        ctx.service.invalidate_cache(ws_id)
                        ctx.service.invalidate_cache(ws["id"])
                        self._send_json(HTTPStatus.OK, {"ok": True, "workspace": ws})
                        return
                    if method == "DELETE":
                        deleted = ctx.config_store.delete_workspace(ws_id)
                        if not deleted:
                            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "指定のワークスペースが見つかりません。"})
                            return
                        ctx.service.invalidate_cache(ws_id)
                        self._send_json(HTTPStatus.OK, {"ok": True, "deleted_id": ws_id})
                        return

                elif route_name == "workspace_test" and method == "POST":
                    ws_id = groups[0]
                    result = ctx.service.test_workspace(ws_id)
                    self._send_json(HTTPStatus.OK, result)
                    return

                elif route_name == "workspace_data" and method == "GET":
                    ws_id = groups[0]
                    refresh_flag = (query.get("refresh") or ["0"])[0].lower() in ("1", "true", "yes")
                    snapshot = ctx.service.get_snapshot(ws_id, force_refresh=refresh_flag)
                    self._send_json(HTTPStatus.OK, {"ok": True, **snapshot})
                    return

                elif route_name == "demo_reset" and method == "POST":
                    ws_id = groups[0]
                    snapshot = ctx.service.reset_demo(ws_id)
                    self._send_json(HTTPStatus.OK, {"ok": True, **snapshot})
                    return

                elif route_name == "channel_members" and method in ("POST", "DELETE"):
                    ws_id, ch_id = groups
                    body = _parse_json_body(self)
                    user_ids = _extract_id_list(body, "user_ids", "user_id")
                    if method == "POST":
                        result = ctx.service.add_members_to_channel(ws_id, ch_id, user_ids)
                    else:
                        result = ctx.service.remove_members_from_channel(ws_id, ch_id, user_ids)
                    self._send_json(HTTPStatus.OK, result)
                    return

                elif route_name == "user_channels" and method in ("POST", "DELETE"):
                    ws_id, user_id = groups
                    body = _parse_json_body(self)
                    channel_ids = _extract_id_list(body, "channel_ids", "channel_id")
                    action = "add" if method == "POST" else "remove"
                    result = ctx.service.update_user_channels(ws_id, user_id, action, channel_ids)
                    self._send_json(HTTPStatus.OK, result)
                    return

                self._send_json(
                    HTTPStatus.METHOD_NOT_ALLOWED,
                    {"ok": False, "error": f"許可されていないメソッドです: {method} {path}"},
                )

            except ConfigError as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": str(exc), "error_code": "config_error"},
                )
            except SlackManagerError as exc:
                self._send_json(
                    exc.status,
                    {"ok": False, "error": exc.message, "error_code": exc.code},
                )
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": f"サーバー内部エラーが発生しました: {exc}", "error_code": "internal_error"},
                )

        @staticmethod
        def _match_route(path: str, patterns: List[Tuple[str, str]]) -> Optional[Tuple[str, Tuple[str, ...]]]:
            for pattern, name in patterns:
                match = re.match(pattern, path)
                if match:
                    return name, match.groups()
            return None

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._dispatch("POST")

        def do_PUT(self) -> None:  # noqa: N802
            self._dispatch("PUT")

        def do_DELETE(self) -> None:  # noqa: N802
            self._dispatch("DELETE")

    return ManagerRequestHandler


def create_server(
    host: str,
    port: int,
    config_path: Optional[Path] = None,
) -> Tuple[ThreadingHTTPServer, AppContext]:
    ctx = AppContext(config_path=config_path)
    handler = make_handler(ctx)
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server, ctx


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Slackチャンネル参加ユーザー管理Webアプリ（ローカルサーバー）"
    )
    parser.add_argument("--config", type=Path, default=None, help="JSON設定ファイルパス（既定: ./config.json）")
    parser.add_argument("--host", type=str, default=None, help="バインドホスト（設定ファイルの値を上書き）")
    parser.add_argument("--port", type=int, default=None, help="ポート番号（設定ファイルの値を上書き）")
    parser.add_argument("--open", dest="open_browser", action="store_true", help="起動時にブラウザを自動で開く")
    args = parser.parse_args()

    try:
        temp_store = ConfigStore(args.config)
        server_cfg = temp_store.get_server_settings()
    except ConfigError as exc:
        print(f"[設定エラー] {exc}")
        raise SystemExit(1) from exc

    host = args.host or server_cfg["host"]
    port = args.port if args.port is not None else int(server_cfg["port"])
    open_browser = args.open_browser or bool(server_cfg.get("open_browser", False))

    server, ctx = create_server(host, port, config_path=args.config)
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{display_host}:{server.server_port}/"

    print("=" * 60)
    print("Slack Channel Manager が起動しました")
    print(f"  URL         : {url}")
    print(f"  設定ファイル : {ctx.config_store.path}")
    print(f"  Slack SDK   : {'利用可能' if HAS_SLACK_SDK else '未インストール（標準ライブラリで動作）'}")
    print("  終了するには Ctrl+C を押してください")
    print("=" * 60)

    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nサーバーを停止しています...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
