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
