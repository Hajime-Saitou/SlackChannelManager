# SlackChannelManager/test_app.py
# Copyright 2026, Hajime Saito. All rights reserved.
# MIT License. See LICENSE file in the project root for full license information.
# https://github.com/Hajime-Saitou/SlackChannelManager

"""Slack Channel Manager の自動テスト."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from app import create_server
from config_loader import MASK_MARKER, resolve_token
from slack_client import SlackManagerError, format_slack_error


class TestSlackChannelManager(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmpdir.name)
        self.config_path = self.tmp_path / "config.json"
        self.audit_log_path = self.tmp_path / "audit.json"

        initial_cfg = {
            "server": {"host": "127.0.0.1", "port": 8000, "open_browser": False},
            "defaults": {
                "include_private_channels": True,
                "include_archived_channels": False,
                "include_bots": False,
                "include_deactivated": False,
                "request_timeout_sec": 10,
                "audit_log_path": str(self.audit_log_path),
            },
            "workspaces": [
                {
                    "id": "demo-product",
                    "name": "プロダクト開発 (デモ)",
                    "mode": "demo",
                    "token": "",
                    "description": "テスト1",
                },
                {
                    "id": "demo-corporate",
                    "name": "コーポレート (デモ)",
                    "mode": "demo",
                    "token": "",
                    "description": "テスト2",
                },
                {
                    "id": "slack-test",
                    "name": "Slackテスト",
                    "mode": "slack",
                    "token": "xoxb-1234567890-secret-token-9999",
                    "description": "マスク確認用",
                },
            ],
        }
        self.config_path.write_text(json.dumps(initial_cfg, ensure_ascii=False), encoding="utf-8")

        self.server, self.ctx = create_server("127.0.0.1", 0, config_path=self.config_path)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=3)
        self._tmpdir.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        headers: dict | None = None,
    ) -> tuple[int, str, dict]:
        req_headers = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(
            f"{self.base_url}{path}", data=data, headers=req_headers, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, raw, dict(resp.headers)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            return exc.code, raw, dict(exc.headers)

    def _get_json(self, path: str) -> tuple[int, dict]:
        status, raw, _ = self._request("GET", path)
        return status, json.loads(raw)

    def test_static_files_and_traversal_block(self) -> None:
        status, html, _ = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Slack Channel Manager", html)
        # チャンネル管理ページのユーザーフィルター（デフォルト: ワークスペースユーザー/ゲストON、Bot OFF）
        self.assertIn('id="chkFilterWorkspaceUsers" checked', html)
        self.assertIn('id="chkFilterGuests" checked', html)
        self.assertIn('id="chkFilterExternal" checked', html)
        self.assertIn('id="chkFilterBots">', html)
        # ユーザー管理ページ左サイドバーのフィルター（デフォルト: ユーザー/ゲストON）
        self.assertIn('id="chkShowWorkSpaceUsers" checked', html)
        self.assertIn('id="chkShowGuests" checked', html)
        self.assertIn('id="chkShowExternal" checked', html)

        status, css, _ = self._request("GET", "/static/style.css")
        self.assertEqual(status, 200)
        self.assertIn("--topbar-bg", css)

        status, js, _ = self._request("GET", "/static/app.js")
        self.assertEqual(status, 200)
        self.assertIn("loadWorkspaceData", js)
        self.assertIn("matchesChannelMemberTypeFilter", js)
        self.assertIn("chkFilterExternal", js)
        self.assertIn("resetDetailScroll", js)
        self.assertIn("renderChannelConnectBadges", js)

        status, _, _ = self._request("GET", "/static/../app.py")
        self.assertEqual(status, 403)

    def test_config_masks_tokens_and_preserves_on_update(self) -> None:
        status, cfg = self._get_json("/api/config")
        self.assertEqual(status, 200)
        slack_ws = next(w for w in cfg["workspaces"] if w["id"] == "slack-test")
        self.assertNotIn("secret-token", json.dumps(cfg))
        self.assertIn(MASK_MARKER, slack_ws["token_masked"])
        self.assertTrue(slack_ws["token_configured"])

        # マスク文字列のまま更新しても生トークンが維持される
        status, raw, _ = self._request(
            "PUT",
            "/api/workspaces/slack-test",
            {
                "id": "slack-test",
                "name": "Slackテスト更新",
                "mode": "slack",
                "token": slack_ws["token_masked"],
                "description": "更新済み",
            },
        )
        self.assertEqual(status, 200, raw)
        saved_raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        saved_ws = next(w for w in saved_raw["workspaces"] if w["id"] == "slack-test")
        self.assertEqual(saved_ws["token"], "xoxb-1234567890-secret-token-9999")
        self.assertEqual(saved_ws["name"], "Slackテスト更新")

    def test_workspace_crud_and_env_token_resolution(self) -> None:
        with mock.patch.dict(os.environ, {"MY_TEST_SLACK_TOK": "xoxb-from-env-5678"}):
            token, env_name = resolve_token("${MY_TEST_SLACK_TOK}")
            self.assertEqual(token, "xoxb-from-env-5678")
            self.assertEqual(env_name, "MY_TEST_SLACK_TOK")

            status, raw, _ = self._request(
                "POST",
                "/api/workspaces",
                {
                    "id": "ws-env",
                    "name": "環境変数WS",
                    "mode": "slack",
                    "token": "${MY_TEST_SLACK_TOK}",
                },
            )
            self.assertEqual(status, 201, raw)
            created = json.loads(raw)["workspace"]
            self.assertTrue(created["token_configured"])
            self.assertEqual(created["token_env_var"], "MY_TEST_SLACK_TOK")

        status, raw, _ = self._request("DELETE", "/api/workspaces/ws-env")
        self.assertEqual(status, 200, raw)

    def test_csrf_origin_check(self) -> None:
        status, _, _ = self._request(
            "POST",
            "/api/config/reload",
            {},
            headers={"Origin": "https://evil.example.com"},
        )
        self.assertEqual(status, 403)

    def test_demo_workspace_switching_and_channel_member_ops(self) -> None:
        # ワークスペース1と2で別データが返る
        s1, d1 = self._get_json("/api/workspaces/demo-product/data")
        s2, d2 = self._get_json("/api/workspaces/demo-corporate/data")
        self.assertEqual(s1, 200)
        self.assertEqual(s2, 200)
        self.assertNotEqual(d1["team_name"], d2["team_name"])
        self.assertTrue(any(c["name"] == "dev-backend" for c in d1["channels"]))
        self.assertTrue(any(c["name"] == "hr-recruiting" for c in d2["channels"]))
        conn_ch = next(c for c in d1["channels"] if c["id"] == "C01CONN01")
        self.assertTrue(conn_ch["is_ext_shared"])
        self.assertTrue(conn_ch["is_shared"])
        self.assertEqual(len(conn_ch["shared_team_ids"]), 2)
        external = next(u for u in d1["users"] if u["id"] == "U12EXT")
        self.assertTrue(external["is_external"])

        # チャンネルに対してユーザー追加 (U03SUZ を C01DEVBE1 へ)
        status, raw, _ = self._request(
            "POST",
            "/api/workspaces/demo-product/channels/C01DEVBE1/members",
            {"user_ids": ["U03SUZ", "U04TAK"]},
        )
        self.assertEqual(status, 200, raw)
        res = json.loads(raw)
        self.assertTrue(res["ok"])
        self.assertEqual(set(res["succeeded"]), {"U03SUZ", "U04TAK"})

        # チャンネルからユーザー削除
        status, raw, _ = self._request(
            "DELETE",
            "/api/workspaces/demo-product/channels/C01DEVBE1/members",
            {"user_ids": ["U03SUZ"]},
        )
        self.assertEqual(status, 200, raw)
        res = json.loads(raw)
        self.assertTrue(res["ok"])

        # #general からの削除は拒否される
        status, raw, _ = self._request(
            "DELETE",
            "/api/workspaces/demo-product/channels/C01GEN001/members",
            {"user_ids": ["U02TAN"]},
        )
        self.assertEqual(status, 200, raw)
        res = json.loads(raw)
        self.assertFalse(res["ok"])
        self.assertEqual(res["failed"][0]["error_code"], "cant_kick_from_general")

        # ユーザーに対してチャンネルの追加・削除
        status, raw, _ = self._request(
            "POST",
            "/api/workspaces/demo-product/users/U08NAK/channels",
            {"channel_ids": ["C01DEVBE1", "C01DEVFE1"]},
        )
        self.assertEqual(status, 200, raw)
        self.assertTrue(json.loads(raw)["ok"])

        status, raw, _ = self._request(
            "DELETE",
            "/api/workspaces/demo-product/users/U08NAK/channels",
            {"channel_ids": ["C01DEVFE1"]},
        )
        self.assertEqual(status, 200, raw)
        self.assertTrue(json.loads(raw)["ok"])

        # 状態確認
        _, after = self._get_json("/api/workspaces/demo-product/data")
        be = next(c for c in after["channels"] if c["id"] == "C01DEVBE1")
        fe = next(c for c in after["channels"] if c["id"] == "C01DEVFE1")
        self.assertIn("U08NAK", be["members"])
        self.assertIn("U04TAK", be["members"])
        self.assertNotIn("U03SUZ", be["members"])
        self.assertNotIn("U08NAK", fe["members"])

        # 監査ログ確認
        status, audit = self._get_json("/api/audit?workspace_id=demo-product")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(audit["entries"]), 6)
        self.assertTrue(self.audit_log_path.exists())

        # リセット確認
        status, raw, _ = self._request("POST", "/api/workspaces/demo-product/demo/reset", {})
        self.assertEqual(status, 200, raw)
        reset_snap = json.loads(raw)
        be_reset = next(c for c in reset_snap["channels"] if c["id"] == "C01DEVBE1")
        self.assertNotIn("U08NAK", be_reset["members"])

    def test_slack_error_localization_and_missing_scope(self) -> None:
        msg = format_slack_error("missing_scope", "groups:read")
        self.assertIn("groups:read", msg)
        self.assertIn("Bot", format_slack_error("not_in_channel"))
        err = SlackManagerError(msg, code="missing_scope")
        self.assertEqual(err.code, "missing_scope")

    def test_slack_mode_snapshot_and_membership_with_mock_client(self) -> None:
        fake_client = mock.Mock()
        fake_client.backend_name = "mock"
        fake_client.token_type = "bot"
        invite_attempts = {"count": 0}
        join_calls = []

        def fake_call(method: str, params=None, http_method: str = "GET"):
            if method == "auth.test":
                return {"ok": True, "team": "MockCorp", "team_id": "T123", "user": "mgr", "user_id": "U999"}
            if method == "users.info" and params["user"] == "U003":
                return {
                    "ok": True,
                    "user": {
                        "id": "U003",
                        "name": "partner",
                        "real_name": "Partner User",
                        "team_id": "T999",
                        "profile": {"display_name": "partner"},
                    },
                }
            if method == "users.info":
                raise SlackManagerError(
                    format_slack_error("user_not_found"), code="user_not_found"
                )
            if method == "conversations.join":
                join_calls.append(params["channel"])
                return {"ok": True}
            if method == "conversations.invite":
                invite_attempts["count"] += 1
                if params["channel"] == "C100" and invite_attempts["count"] == 1:
                    raise SlackManagerError(format_slack_error("not_in_channel"), code="not_in_channel")
                if params["channel"] == "C200":
                    raise SlackManagerError(format_slack_error("not_in_channel"), code="not_in_channel")
                return {"ok": True}
            if method == "conversations.kick":
                if params["user"] == "U001":
                    raise SlackManagerError(format_slack_error("cant_kick_self"), code="cant_kick_self")
                return {"ok": True}
            return {"ok": True}

        def fake_paginate(method: str, items_key: str, params=None):
            if method == "conversations.list":
                return [
                    {"id": "C100", "name": "eng", "is_private": False, "is_archived": False, "is_ext_shared": True, "is_shared": True, "shared_team_ids": ["T123", "T999"], "topic": {"value": "eng"}, "purpose": {"value": ""}},
                    {"id": "C200", "name": "secret", "is_private": True, "is_archived": False, "topic": {"value": ""}, "purpose": {"value": ""}, "num_members": 3},
                ]
            if method == "users.list":
                return [
                    {"id": "U001", "name": "alice", "real_name": "Alice", "profile": {"email": "a@example.com"}},
                    {"id": "U002", "name": "bob", "real_name": "Bob", "is_ultra_restricted": True, "profile": {"email": "b@example.com"}},
                ]
            if method == "conversations.members":
                if params["channel"] == "C200":
                    raise SlackManagerError(format_slack_error("not_in_channel"), code="not_in_channel")
                return ["U001", "U003", "U004"]
            return []

        fake_client.call.side_effect = fake_call
        fake_client.paginate.side_effect = fake_paginate

        with mock.patch.object(self.ctx.service, "_make_slack_client", return_value=fake_client):
            snap = self.ctx.service.get_snapshot("slack-test", force_refresh=True)
            self.assertEqual(snap["team_name"], "MockCorp")
            self.assertEqual(snap["token_type"], "bot")
            c100 = next(c for c in snap["channels"] if c["id"] == "C100")
            c200 = next(c for c in snap["channels"] if c["id"] == "C200")
            bob = next(u for u in snap["users"] if u["id"] == "U002")
            external = next(u for u in snap["users"] if u["id"] == "U003")
            unresolved = next(u for u in snap["users"] if u["id"] == "U004")
            self.assertTrue(bob["is_guest"])
            self.assertTrue(bob["is_single_channel_guest"])
            self.assertTrue(external["is_external"])
            self.assertEqual(external["real_name"], "Partner User")
            self.assertTrue(unresolved["is_external_unverified"])
            self.assertTrue(unresolved["profile_unavailable"])
            self.assertTrue(c100["members_accessible"])
            self.assertTrue(c100["is_ext_shared"])
            self.assertEqual(c100["shared_team_ids"], ["T123", "T999"])
            self.assertEqual(c100["members"], ["U001", "U003", "U004"])
            self.assertFalse(c200["members_accessible"])
            self.assertTrue(any("Bot Token" in w for w in snap["warnings"]))
            self.assertTrue(any("プロフィールを取得できませんでした" in w for w in snap["warnings"]))

            # パブリックチャンネルで not_in_channel → conversations.join → 再試行成功
            add_res = self.ctx.service.add_members_to_channel("slack-test", "C100", ["U002"])
            self.assertTrue(add_res["ok"])
            self.assertEqual(join_calls, ["C100"])
            snap_cached = self.ctx.service.get_snapshot("slack-test", force_refresh=False)
            c100_after = next(c for c in snap_cached["channels"] if c["id"] == "C100")
            self.assertEqual(c100_after["members"], ["U001", "U002", "U003", "U004"])

            # プライベートチャンネルでは conversations.join を呼ばない
            priv_res = self.ctx.service.add_members_to_channel("slack-test", "C200", ["U002"])
            self.assertFalse(priv_res["ok"])
            self.assertEqual(join_calls, ["C100"])

            rm_res = self.ctx.service.remove_members_from_channel("slack-test", "C100", ["U001", "U002"])
            self.assertFalse(rm_res["ok"])
            self.assertEqual(rm_res["succeeded"], ["U002"])
            self.assertEqual(rm_res["failed"][0]["error_code"], "cant_kick_self")


if __name__ == "__main__":
    unittest.main()
