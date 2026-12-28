"""Unit tests for GitHub-native CLI tools (github_issues_cli, github_actions_cli, docs_cli)."""
import argparse
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from hooks.verify_evidence import verify
from tools import common, docs_cli, github_actions_cli, github_issues_cli


class TestGitHubTools(unittest.TestCase):
    def _run_isolated(self, func, args, env_overrides=None):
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

    def test_docs_cli_search_and_get_adr_301(self):
        search_out = self._run_isolated(docs_cli.cmd_search, argparse.Namespace(query="probes"))
        self.assertEqual(len(search_out["hits"]), 1)
        self.assertEqual(search_out["hits"][0]["id"], "ADR-301")

        get_out = self._run_isolated(docs_cli.cmd_get, argparse.Namespace(id="ADR-301", file=None))
        self.assertEqual(get_out["id"], "ADR-301")
        self.assertIn("runAsNonRoot", get_out["content"])

    def test_github_issues_demo_mode_isolates_mutations(self):
        fixture = common.DEMO_DATA_DIR / "github_issues.json"
        before = fixture.read_text(encoding="utf-8")

        out = self._run_isolated(
            github_issues_cli.cmd_comment,
            argparse.Namespace(number=142, message="Test comment", repo=None),
        )
        self.assertTrue(out["comment_added"])
        self.assertEqual(fixture.read_text(encoding="utf-8"), before)

    def test_github_issues_live_get_and_comment(self):
        fake_issue = json.dumps(
            {
                "number": 2,
                "title": "Demo Issue",
                "state": "OPEN",
                "labels": [{"name": "devops"}],
                "url": "https://github.com/dajoen/agentic-engineering-/issues/2",
                "body": "Implement probes",
            }
        )
        with mock.patch.object(github_issues_cli, "_run_gh", return_value=fake_issue):
            out = self._run_isolated(
                github_issues_cli.cmd_get,
                argparse.Namespace(number=2, repo=None),
                env_overrides={"DEMO_MODE": "false"},
            )
            self.assertEqual(out["number"], 2)
            self.assertEqual(out["labels"], ["devops"])

        fake_comment_url = "https://github.com/dajoen/agentic-engineering-/issues/2#issuecomment-123\n"
        with mock.patch.object(github_issues_cli, "_run_gh", return_value=fake_comment_url):
            out = self._run_isolated(
                github_issues_cli.cmd_comment,
                argparse.Namespace(number=2, message="All green", repo=None),
                env_overrides={"DEMO_MODE": "false"},
            )
            self.assertEqual(out["mode"], "live")
            self.assertIn("issuecomment-123", out["comment_url"])

    def test_github_actions_demo_logs_errors_only(self):
        out = self._run_isolated(
            github_actions_cli.cmd_logs,
            argparse.Namespace(run_id=52291855600, errors_only=True, repo=None),
        )
        self.assertEqual(out["returned_lines_count"], 3)
        self.assertTrue(all("INFO" not in line for line in out["lines"]))

    def test_github_actions_live_status_pass_and_fail(self):
        ok_run = json.dumps(
            [
                {
                    "databaseId": 999,
                    "workflowName": "CI",
                    "headBranch": "main",
                    "status": "completed",
                    "conclusion": "success",
                    "url": "https://github.com/dajoen/agentic-engineering-/actions/runs/999",
                }
            ]
        )
        with mock.patch.object(github_actions_cli, "_run_gh", return_value=ok_run):
            with self.assertRaises(SystemExit) as ctx:
                self._run_isolated(
                    github_actions_cli.cmd_status,
                    argparse.Namespace(branch="main", workflow=None, repo=None),
                    env_overrides={"DEMO_MODE": "false"},
                )
            self.assertEqual(ctx.exception.code, 0)

        fail_run = ok_run.replace("success", "failure")
        with mock.patch.object(github_actions_cli, "_run_gh", return_value=fail_run):
            with self.assertRaises(SystemExit) as ctx:
                self._run_isolated(
                    github_actions_cli.cmd_status,
                    argparse.Namespace(branch="main", workflow=None, repo=None),
                    env_overrides={"DEMO_MODE": "false"},
                )
            self.assertEqual(ctx.exception.code, 1)

    def test_docs_cli_rejects_path_traversal(self):
        with self.assertRaises(SystemExit) as ctx:
            self._run_isolated(docs_cli.cmd_get, argparse.Namespace(id=None, file="../README.md"))
        self.assertEqual(ctx.exception.code, 1)

    def test_live_gh_invalid_or_unexpected_json_emits_compact_error(self):
        for payload in ("not-json", "null", "[]"):
            buf = io.StringIO()
            with (
                mock.patch.object(github_issues_cli, "_run_gh", return_value=payload),
                mock.patch.dict(os.environ, {"DEMO_MODE": "false"}, clear=False),
                redirect_stdout(buf),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    common.run_cli(github_issues_cli.cmd_get, argparse.Namespace(number=2, repo=None))
            self.assertEqual(ctx.exception.code, 1)
            err = json.loads(buf.getvalue())
            self.assertIn("error", err)

        for payload in ("not-json", "null", '{"err": 1}', "[1]"):
            buf = io.StringIO()
            with (
                mock.patch.object(github_actions_cli, "_run_gh", return_value=payload),
                mock.patch.dict(os.environ, {"DEMO_MODE": "false"}, clear=False),
                redirect_stdout(buf),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    common.run_cli(
                        github_actions_cli.cmd_status,
                        argparse.Namespace(branch="main", workflow=None, repo=None),
                    )
            self.assertEqual(ctx.exception.code, 1)
            err = json.loads(buf.getvalue())
            self.assertIn("error", err)

    def test_github_story_execution_policy_blocks_when_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, report = verify(
                "github_story_execution",
                evidence_log=Path(tmp) / "empty.jsonl",
                workspace_fingerprint="fp-gh",
            )
            self.assertEqual(code, 2)
            self.assertEqual(report["required_count"], 7)
            self.assertIn("github_actions_checked", report["missing_evidence"])
            self.assertIn("docs_adr_checked", report["missing_evidence"])


if __name__ == "__main__":
    unittest.main()
