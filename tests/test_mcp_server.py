"""Unit tests for tools/mcp_server.py (curated zero-dependency stdio MCP server)."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import common, mcp_server


class TestMcpServer(unittest.TestCase):
    def _call_isolated(self, msg: dict):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with (
                mock.patch.object(common, "EVIDENCE_DIR", tmp_path / ".evidence"),
                mock.patch.object(common, "EVIDENCE_LOG", tmp_path / ".evidence" / "evidence_log.jsonl"),
                mock.patch.object(common, "DEMO_STATE_DIR", tmp_path / ".evidence" / "demo_state"),
                mock.patch.dict(os.environ, {"DEMO_MODE": "true"}, clear=False),
            ):
                return mcp_server.handle_message(msg)

    def test_initialize_and_tools_list_return_curated_surface(self):
        init_resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "agentic-devops-curated-mcp")

        list_resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = list_resp["result"]["tools"]
        names = [t["name"] for t in tools]
        self.assertEqual(
            names,
            [
                "get_github_issue",
                "read_adr",
                "validate_k8s_manifest",
                "get_ci_error_logs",
                "verify_evidence_gate",
            ],
        )

    def test_tools_call_read_adr_and_validate_k8s(self):
        adr_resp = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "read_adr", "arguments": {"id": "ADR-301"}},
            }
        )
        self.assertFalse(adr_resp["result"]["isError"])
        payload = json.loads(adr_resp["result"]["content"][0]["text"])
        self.assertEqual(payload["id"], "ADR-301")

        k8s_ok = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "validate_k8s_manifest", "arguments": {"file": "k8s/deployment.yaml"}},
            }
        )
        self.assertFalse(k8s_ok["result"]["isError"])
        self.assertEqual(json.loads(k8s_ok["result"]["content"][0]["text"])["status"], "PASS")

        k8s_fail = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "validate_k8s_manifest",
                    "arguments": {"file": "k8s/deployment-broken-demo.yaml", "record": False},
                },
            }
        )
        self.assertTrue(k8s_fail["result"]["isError"])
        self.assertEqual(json.loads(k8s_fail["result"]["content"][0]["text"])["status"], "FAIL")

    def test_tools_call_filtered_ci_logs_and_github_issue(self):
        issue_resp = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "get_github_issue", "arguments": {"number": 142}},
            }
        )
        self.assertFalse(issue_resp["result"]["isError"])
        self.assertEqual(json.loads(issue_resp["result"]["content"][0]["text"])["number"], 142)

        logs_resp = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "get_ci_error_logs", "arguments": {"run_id": 52291855600, "errors_only": True}},
            }
        )
        self.assertFalse(logs_resp["result"]["isError"])
        logs_data = json.loads(logs_resp["result"]["content"][0]["text"])
        self.assertEqual(logs_data["returned_lines_count"], 3)

    def test_tools_call_verify_evidence_gate_blocked_and_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp) / ".evidence"
            log_path = evidence_dir / "evidence_log.jsonl"
            with (
                mock.patch.object(common, "EVIDENCE_DIR", evidence_dir),
                mock.patch.object(common, "EVIDENCE_LOG", log_path),
                mock.patch.object(mcp_server, "verify") as m_verify,
            ):
                m_verify.return_value = (2, {"status": "BLOCKED", "missing_evidence": ["lint_passed"]})
                blocked = mcp_server.handle_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 8,
                        "method": "tools/call",
                        "params": {"name": "verify_evidence_gate", "arguments": {"task_type": "code_review"}},
                    }
                )
                self.assertTrue(blocked["result"]["isError"])
                self.assertEqual(json.loads(blocked["result"]["content"][0]["text"])["status"], "BLOCKED")
                m_verify.assert_called_with("code_review")

                m_verify.return_value = (0, {"status": "PASS", "passed_count": 3, "required_count": 3})
                passed = mcp_server.handle_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 9,
                        "method": "tools/call",
                        "params": {"name": "verify_evidence_gate", "arguments": {"task_type": "code_review"}},
                    }
                )
                self.assertFalse(passed["result"]["isError"])
                self.assertEqual(json.loads(passed["result"]["content"][0]["text"])["status"], "PASS")
                self.assertEqual(m_verify.call_count, 2)
            self.assertFalse(log_path.exists())

    def test_rejects_path_traversal_and_boolean_ints_and_malformed_requests(self):
        traversal = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "validate_k8s_manifest", "arguments": {"file": "../../etc/passwd"}},
            }
        )
        self.assertTrue(traversal["result"]["isError"])
        self.assertIn("outside repository root", traversal["result"]["content"][0]["text"])

        dotfile = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 101,
                "method": "tools/call",
                "params": {"name": "validate_k8s_manifest", "arguments": {"file": ".env", "record": False}},
            }
        )
        self.assertTrue(dotfile["result"]["isError"])
        self.assertIn("Hidden files", dotfile["result"]["content"][0]["text"])

        non_yaml = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 102,
                "method": "tools/call",
                "params": {"name": "validate_k8s_manifest", "arguments": {"file": "README.md", "record": False}},
            }
        )
        self.assertTrue(non_yaml["result"]["isError"])
        self.assertIn(".yaml/.yml", non_yaml["result"]["content"][0]["text"])

        abs_path = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 103,
                "method": "tools/call",
                "params": {
                    "name": "validate_k8s_manifest",
                    "arguments": {"file": str(common.ROOT / "k8s" / "deployment.yaml"), "record": False},
                },
            }
        )
        self.assertTrue(abs_path["result"]["isError"])
        self.assertIn("Absolute path", abs_path["result"]["content"][0]["text"])

        bad_record = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 104,
                "method": "tools/call",
                "params": {
                    "name": "validate_k8s_manifest",
                    "arguments": {"file": "k8s/nonexistent.yaml", "record": "yes"},
                },
            }
        )
        self.assertTrue(bad_record["result"]["isError"])
        self.assertIn("'record' must be a boolean", bad_record["result"]["content"][0]["text"])

        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp)
            bad_utf8 = fake_root / "k8s" / "binary.yaml"
            bad_utf8.parent.mkdir(parents=True, exist_ok=True)
            bad_utf8.write_bytes(b"\xff\xfe\x00\x01")
            with mock.patch.object(mcp_server, "ROOT", fake_root):
                utf8_err = self._call_isolated(
                    {
                        "jsonrpc": "2.0",
                        "id": 105,
                        "method": "tools/call",
                        "params": {
                            "name": "validate_k8s_manifest",
                            "arguments": {"file": "k8s/binary.yaml", "record": False},
                        },
                    }
                )
        self.assertTrue(utf8_err["result"]["isError"])
        self.assertIn("UTF-8", utf8_err["result"]["content"][0]["text"])

        bool_issue = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {"name": "get_github_issue", "arguments": {"number": True}},
            }
        )
        self.assertTrue(bool_issue["result"]["isError"])

        bool_run = self._call_isolated(
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {"name": "get_ci_error_logs", "arguments": {"run_id": False}},
            }
        )
        self.assertTrue(bool_run["result"]["isError"])

        with mock.patch.dict(os.environ, {"DEMO_MODE": "false"}, clear=False):
            for bad_repo in (123, True, None, "", "   "):
                bad_issue_repo = mcp_server.handle_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 122,
                        "method": "tools/call",
                        "params": {"name": "get_github_issue", "arguments": {"number": 2, "repo": bad_repo}},
                    }
                )
                self.assertTrue(bad_issue_repo["result"]["isError"])
                self.assertIn("'repo' must be a non-empty string", bad_issue_repo["result"]["content"][0]["text"])

                bad_logs_repo = mcp_server.handle_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 123,
                        "method": "tools/call",
                        "params": {"name": "get_ci_error_logs", "arguments": {"run_id": 1, "repo": bad_repo}},
                    }
                )
                self.assertTrue(bad_logs_repo["result"]["isError"])
                self.assertIn("'repo' must be a non-empty string", bad_logs_repo["result"]["content"][0]["text"])

        for bad_task_type in (False, 0, [], {}, None, "", "   "):
            bad_gate = self._call_isolated(
                {
                    "jsonrpc": "2.0",
                    "id": 120,
                    "method": "tools/call",
                    "params": {"name": "verify_evidence_gate", "arguments": {"task_type": bad_task_type}},
                }
            )
            self.assertTrue(bad_gate["result"]["isError"], f"Expected error for task_type={bad_task_type!r}")
            self.assertIn("'task_type' must be a non-empty string", bad_gate["result"]["content"][0]["text"])

        with mock.patch.object(mcp_server, "verify", return_value=(0, {"status": "PASS"})) as m_verify:
            default_gate = mcp_server.handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 121,
                    "method": "tools/call",
                    "params": {"name": "verify_evidence_gate", "arguments": {}},
                }
            )
            self.assertFalse(default_gate["result"]["isError"])
            m_verify.assert_called_once_with("github_story_execution")

        non_obj = mcp_server.handle_message([1, 2, 3])
        self.assertEqual(non_obj["error"]["code"], -32600)

        bad_params = mcp_server.handle_message({"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": "bad"})
        self.assertEqual(bad_params["error"]["code"], -32602)

        null_params = mcp_server.handle_message({"jsonrpc": "2.0", "id": 130, "method": "tools/list", "params": None})
        self.assertEqual(null_params["error"]["code"], -32602)

        bad_args = mcp_server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 14,
                "method": "tools/call",
                "params": {"name": "read_adr", "arguments": "not-a-dict"},
            }
        )
        self.assertEqual(bad_args["error"]["code"], -32602)

        null_args = mcp_server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 140,
                "method": "tools/call",
                "params": {"name": "verify_evidence_gate", "arguments": None},
            }
        )
        self.assertEqual(null_args["error"]["code"], -32602)

        with mock.patch.object(mcp_server, "verify", return_value=(0, {"status": "PASS"})):
            omitted_args = mcp_server.handle_message(
                {"jsonrpc": "2.0", "id": 141, "method": "tools/call", "params": {"name": "verify_evidence_gate"}}
            )
            self.assertFalse(omitted_args["result"]["isError"])

    def test_serve_stdio_handles_requests_and_parse_errors(self):
        req_lines = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
                "{invalid json",
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "unknown/method"}),
            ]
        )
        out = io.StringIO()
        mcp_server.serve_stdio(stdin=io.StringIO(req_lines + "\n"), stdout=out)
        responses = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(responses), 3)
        self.assertEqual(responses[0]["result"], {})
        self.assertEqual(responses[1]["error"]["code"], -32700)
        self.assertEqual(responses[2]["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
