"""Unit tests for local DevOps CLI wrappers (demo isolation & live-mode hardening)."""
import argparse
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import bamboo_cli, common, confluence_cli, jira_cli, rancher_k8s_cli


class TestToolsCli(unittest.TestCase):
    def _run_with_isolated_state(self, func, args, env_overrides=None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            buf = io.StringIO()
            env = {"DEMO_MODE": "true"}
            if env_overrides:
                env.update(env_overrides)
            with (
                mock.patch.object(common, "EVIDENCE_DIR", tmp_path / ".evidence"),
                mock.patch.object(common, "EVIDENCE_LOG", tmp_path / ".evidence" / "evidence_log.jsonl"),
                mock.patch.object(common, "DEMO_STATE_DIR", tmp_path / ".evidence" / "demo_state"),
                mock.patch.dict(os.environ, env, clear=False),
                redirect_stdout(buf),
            ):
                func(args)
            return json.loads(buf.getvalue())

    def test_demo_mutations_do_not_modify_tracked_demo_data(self):
        jira_fixture = common.DEMO_DATA_DIR / "jira_issues.json"
        before = jira_fixture.read_text(encoding="utf-8")

        result = self._run_with_isolated_state(
            jira_cli.cmd_comment,
            argparse.Namespace(key="DEVOPS-142", message="Isolated test comment"),
        )
        self.assertTrue(result["comment_added"])
        self.assertEqual(jira_fixture.read_text(encoding="utf-8"), before)

    def test_jira_live_get_handles_null_fields(self):
        fake_resp = {
            "key": "DEVOPS-999",
            "fields": {"summary": "Test", "status": None, "priority": None, "description": None},
        }
        with mock.patch.object(jira_cli, "http_json", return_value=fake_resp) as m_http:
            out = self._run_with_isolated_state(
                jira_cli.cmd_get,
                argparse.Namespace(key="DEVOPS-999"),
                env_overrides={
                    "DEMO_MODE": "false",
                    "JIRA_BASE_URL": "https://jira.example.com",
                    "JIRA_API_TOKEN": "secret",
                    "JIRA_USER_EMAIL": "dev@example.com",
                },
            )
            self.assertEqual(out["key"], "DEVOPS-999")
            self.assertIsNone(out["priority"])
            self.assertEqual(out["description"], "")
            self.assertEqual(m_http.call_args.kwargs["username"], "dev@example.com")

    def test_jira_live_create_includes_priority_and_criteria(self):
        with mock.patch.object(jira_cli, "http_json", return_value={"key": "DEVOPS-200"}) as m_http:
            out = self._run_with_isolated_state(
                jira_cli.cmd_create,
                argparse.Namespace(
                    summary="New story",
                    description="Base description",
                    criteria="AC1;AC2",
                    priority="High",
                ),
                env_overrides={
                    "DEMO_MODE": "false",
                    "JIRA_BASE_URL": "https://jira.example.com",
                    "JIRA_API_TOKEN": "secret",
                },
            )
            self.assertEqual(out["created"], "DEVOPS-200")
            sent_fields = m_http.call_args.kwargs["payload"]["fields"]
            self.assertEqual(sent_fields["priority"], {"name": "High"})
            self.assertIn("- AC1", sent_fields["description"])
            self.assertIn("- AC2", sent_fields["description"])

    def test_jira_live_transition_matches_and_posts(self):
        responses = [
            {"transitions": [{"id": "31", "name": "In Review", "to": {"name": "In Review"}}]},
            {"ok": True},
        ]
        with mock.patch.object(jira_cli, "http_json", side_effect=responses) as m_http:
            out = self._run_with_isolated_state(
                jira_cli.cmd_transition,
                argparse.Namespace(key="DEVOPS-142", status="in review"),
                env_overrides={
                    "DEMO_MODE": "false",
                    "JIRA_BASE_URL": "https://jira.example.com",
                    "JIRA_API_TOKEN": "secret",
                },
            )
            self.assertEqual(out["transition_id"], "31")
            self.assertEqual(m_http.call_count, 2)
            self.assertEqual(m_http.call_args_list[1].kwargs["payload"], {"transition": {"id": "31"}})

    def test_confluence_live_update_escapes_xhtml_and_preserves_space(self):
        existing = {
            "id": "CONF-301",
            "type": "page",
            "title": "ADR-301",
            "space": {"key": "DEVOPS"},
            "version": {"number": 4},
            "body": {"storage": {"value": "<p>Original</p>"}},
        }
        with mock.patch.object(confluence_cli, "http_json", side_effect=[existing, {"ok": True}]) as m_http:
            out = self._run_with_isolated_state(
                confluence_cli.cmd_update,
                argparse.Namespace(page_id="CONF-301", note="Check <probes> & limits"),
                env_overrides={
                    "DEMO_MODE": "false",
                    "CONFLUENCE_BASE_URL": "https://conf.example.com",
                    "CONFLUENCE_API_TOKEN": "secret",
                },
            )
            self.assertEqual(out["version"], 5)
            put_payload = m_http.call_args_list[1].kwargs["payload"]
            self.assertEqual(put_payload["space"], {"key": "DEVOPS"})
            self.assertIn("&lt;probes&gt; &amp; limits", put_payload["body"]["storage"]["value"])
            self.assertNotIn("<probes>", put_payload["body"]["storage"]["value"])

    def test_confluence_live_search_escapes_cql_quotes(self):
        with mock.patch.object(confluence_cli, "http_json", return_value={"results": []}) as m_http:
            self._run_with_isolated_state(
                confluence_cli.cmd_search,
                argparse.Namespace(query='k8s "probes"'),
                env_overrides={
                    "DEMO_MODE": "false",
                    "CONFLUENCE_BASE_URL": "https://conf.example.com",
                    "CONFLUENCE_API_TOKEN": "secret",
                },
            )
            called_url = m_http.call_args.args[0]
            self.assertIn("%5C%22probes%5C%22", called_url)

    def test_bamboo_live_logs_filters_errors_only(self):
        fake_log_json = json.dumps(
            {
                "logEntries": {
                    "logEntry": [
                        {"unstyledLog": "[INFO] Starting build"},
                        {"unstyledLog": "[ERROR] readinessProbe missing"},
                        {"unstyledLog": "[FAIL] K8s stage failed"},
                    ]
                }
            }
        )
        with mock.patch.object(bamboo_cli, "http_request", return_value=fake_log_json):
            out = self._run_with_isolated_state(
                bamboo_cli.cmd_logs,
                argparse.Namespace(build="DEVOPS-LEGACY-41", errors_only=True),
                env_overrides={
                    "DEMO_MODE": "false",
                    "BAMBOO_BASE_URL": "https://bamboo.example.com",
                    "BAMBOO_API_TOKEN": "secret",
                },
            )
            self.assertEqual(out["raw_lines_count"], 3)
            self.assertEqual(out["returned_lines_count"], 2)
            self.assertTrue(all("INFO" not in line for line in out["lines"]))

    def test_rancher_pods_demo_and_live_kubectl_summary(self):
        with self.assertRaises(SystemExit) as ctx:
            self._run_with_isolated_state(
                rancher_k8s_cli.cmd_pods,
                argparse.Namespace(namespace="payments"),
            )
        self.assertEqual(ctx.exception.code, 0)

        kubectl_payload = {
            "items": [
                {
                    "metadata": {"name": "deploy-guard-api", "namespace": "payments"},
                    "spec": {
                        "replicas": 2,
                        "template": {
                            "spec": {
                                "containers": [
                                    {
                                        "image": "registry.internal/api:1.4.2",
                                        "livenessProbe": {"httpGet": {"path": "/healthz"}},
                                        "readinessProbe": {"httpGet": {"path": "/readyz"}},
                                    }
                                ]
                            }
                        },
                    },
                    "status": {"readyReplicas": 2},
                }
            ]
        }
        fake_proc = mock.Mock(returncode=0, stdout=json.dumps(kubectl_payload), stderr="")
        with mock.patch.object(rancher_k8s_cli.subprocess, "run", return_value=fake_proc):
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                buf = io.StringIO()
                with (
                    mock.patch.object(common, "EVIDENCE_DIR", tmp_path / ".evidence"),
                    mock.patch.object(common, "EVIDENCE_LOG", tmp_path / ".evidence" / "evidence_log.jsonl"),
                    mock.patch.dict(os.environ, {"DEMO_MODE": "false"}, clear=False),
                    redirect_stdout(buf),
                ):
                    with self.assertRaises(SystemExit) as exc:
                        rancher_k8s_cli.cmd_workloads(argparse.Namespace(namespace="payments"))
                self.assertEqual(exc.exception.code, 0)
                parsed = json.loads(buf.getvalue())
                self.assertEqual(parsed["workloads"][0]["replicas_ready"], "2/2")
                self.assertTrue(parsed["workloads"][0]["probes_configured"])

    def test_rancher_handles_missing_kubectl_cleanly(self):
        with mock.patch.object(rancher_k8s_cli.subprocess, "run", side_effect=FileNotFoundError()):
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                buf = io.StringIO()
                with (
                    mock.patch.object(common, "EVIDENCE_DIR", tmp_path / ".evidence"),
                    mock.patch.object(common, "EVIDENCE_LOG", tmp_path / ".evidence" / "evidence_log.jsonl"),
                    mock.patch.dict(os.environ, {"DEMO_MODE": "false"}, clear=False),
                    redirect_stdout(buf),
                ):
                    with self.assertRaises(SystemExit) as exc:
                        rancher_k8s_cli.cmd_workloads(argparse.Namespace(namespace="payments"))
                self.assertEqual(exc.exception.code, 1)
                parsed = json.loads(buf.getvalue())
                self.assertIn("kubectl", parsed["error"])


if __name__ == "__main__":
    unittest.main()
