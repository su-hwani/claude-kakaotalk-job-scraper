import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["KJD_STORE"] = str(Path(tempfile.mkdtemp()) / "store.json")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import digest  # noqa: E402

CFG = {"claude_path": "/usr/local/bin/claude", "model": "sonnet"}
NOW = dt.datetime(2026, 12, 24, 1, 0, tzinfo=dt.timezone.utc)


def proc(code, stdout="", stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


def failed_result(reason, status=None):
    # 실제 CLI 출력처럼 사유(result)를 긴 사용량 필드 뒤에 둔다
    return json.dumps({
        "duration_api_ms": 0, "stop_reason": "stop_sequence", "total_cost_usd": 0,
        "usage": {"input_tokens": 0, "output_tokens": 0, "padding": "x" * 600},
        "is_error": True, "subtype": "success", "api_error_status": status, "result": reason,
    })


def ask():
    return digest.ask_claude(CFG, "system", {"type": "object"}, [], "prompt")


class AskClaudeFailureTest(unittest.TestCase):
    def test_expired_login_raises_login_required_with_reason(self):
        out = failed_result("Login reached its time limit · Please run /login")
        with mock.patch.object(digest.subprocess, "run", return_value=proc(1, out)):
            with self.assertRaises(digest.LoginRequired) as ctx:
                ask()
        self.assertIn("Please run /login", str(ctx.exception))

    def test_unauthorized_status_raises_login_required(self):
        out = failed_result("Invalid bearer token", status=401)
        with mock.patch.object(digest.subprocess, "run", return_value=proc(1, out)):
            with self.assertRaises(digest.LoginRequired):
                ask()

    def test_other_error_keeps_reason_hidden_behind_usage_fields(self):
        out = failed_result("Overloaded", status=529)
        with mock.patch.object(digest.subprocess, "run", return_value=proc(1, out)):
            with self.assertRaises(RuntimeError) as ctx:
                ask()
        self.assertNotIsInstance(ctx.exception, digest.LoginRequired)
        self.assertIn("Overloaded", str(ctx.exception))
        self.assertIn("529", str(ctx.exception))

    def test_non_json_failure_reports_stderr(self):
        with mock.patch.object(digest.subprocess, "run", return_value=proc(2, "", "unknown option --json-schema")):
            with self.assertRaises(RuntimeError) as ctx:
                ask()
        self.assertIn("unknown option", str(ctx.exception))

    def test_error_flag_with_zero_exit_is_still_a_failure(self):
        out = failed_result("Please run /login")
        with mock.patch.object(digest.subprocess, "run", return_value=proc(0, out)):
            with self.assertRaises(digest.LoginRequired):
                ask()


def auth_status(**fields):
    return proc(0, json.dumps({"loggedIn": True, "authMethod": "claude.ai", **fields}))


class ClaudeLoginCheckTest(unittest.TestCase):
    def test_logged_out_raises(self):
        with mock.patch.object(digest.subprocess, "run", return_value=proc(1, json.dumps({"loggedIn": False}))):
            with self.assertRaises(digest.LoginRequired):
                digest.claude_login(CFG, NOW)

    def test_expired_login_raises(self):
        with mock.patch.object(digest.subprocess, "run",
                               return_value=auth_status(loginExpiresAt="2026-12-24T00:59:00.000Z")):
            with self.assertRaises(digest.LoginRequired):
                digest.claude_login(CFG, NOW)

    def test_returns_whole_days_left(self):
        with mock.patch.object(digest.subprocess, "run",
                               return_value=auth_status(loginExpiresAt="2026-12-26T12:38:35.356Z")):
            self.assertEqual(digest.claude_login(CFG, NOW), 2)

    def test_unknown_expiry_returns_none(self):
        with mock.patch.object(digest.subprocess, "run", return_value=auth_status()):
            self.assertIsNone(digest.claude_login(CFG, NOW))

    def test_cli_without_auth_status_does_not_block(self):
        with mock.patch.object(digest.subprocess, "run", return_value=proc(1, "", "error: unknown command 'auth'")):
            self.assertIsNone(digest.claude_login(CFG, NOW))


if __name__ == "__main__":
    unittest.main()
