"""Unit tests voor hooks/verify_evidence.py (Policy Gate & YAML parser)."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from hooks.verify_evidence import POLICY_PATH, format_markdown_summary, parse_simple_policy_yaml, verify


def _write_entries(log_path: Path, entries: list[dict]):
    log_path.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")


class TestVerifyEvidence(unittest.TestCase):
    def test_parse_repo_policy_yaml(self):
        policy = parse_simple_policy_yaml(POLICY_PATH)
        self.assertEqual(policy["max_age_minutes"], 60)
        self.assertIn("story_execution", policy["task_policies"])
        self.assertIn("lint_passed", policy["code_bound_evidence"])

    def test_parse_policy_preserves_hash_inside_quotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "policy.yaml"
            p.write_text(
                'version: "1.1"\n'
                "max_age_minutes: 30 # inline comment\n"
                "task_policies:\n"
                "  demo_task:\n"
                '    description: "Check #1 voor release"\n'
                "    required_evidence:\n"
                "      - lint_passed\n",
                encoding="utf-8",
            )
            parsed = parse_simple_policy_yaml(p)
            self.assertEqual(parsed["max_age_minutes"], 30)
            self.assertEqual(parsed["task_policies"]["demo_task"]["description"], "Check #1 voor release")

    def test_parse_policy_rejects_tabs_and_invalid_age(self):
        with tempfile.TemporaryDirectory() as tmp:
            p_tab = Path(tmp) / "tab.yaml"
            p_tab.write_text("task_policies:\n\tbad: true\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                parse_simple_policy_yaml(p_tab)

            p_age = Path(tmp) / "age.yaml"
            p_age.write_text(
                "max_age_minutes: 0\ntask_policies:\n  t:\n    required_evidence:\n      - a\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                parse_simple_policy_yaml(p_age)

    def test_verify_blocks_when_evidence_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "evidence.jsonl"
            code, report = verify("code_review", evidence_log=log, workspace_fingerprint="fp-1")
            self.assertEqual(code, 2)
            self.assertEqual(report["status"], "BLOCKED")
            self.assertEqual(
                report["missing_evidence"],
                ["lint_passed", "tests_passed", "k8s_manifest_validated"],
            )

    def test_verify_blocks_on_stale_code_bound_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "evidence.jsonl"
            now = datetime.now(timezone.utc).isoformat()
            _write_entries(
                log,
                [
                    {
                        "timestamp": now,
                        "evidence_type": "lint_passed",
                        "status": "PASS",
                        "tool": "quality_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "old-fp",
                    },
                    {
                        "timestamp": now,
                        "evidence_type": "tests_passed",
                        "status": "PASS",
                        "tool": "quality_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "new-fp",
                    },
                    {
                        "timestamp": now,
                        "evidence_type": "k8s_manifest_validated",
                        "status": "PASS",
                        "tool": "quality_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "new-fp",
                    },
                ],
            )
            code, report = verify("code_review", evidence_log=log, workspace_fingerprint="new-fp")
            self.assertEqual(code, 2)
            self.assertEqual(report["status"], "BLOCKED")
            self.assertEqual(len(report["stale_evidence"]), 1)
            self.assertEqual(report["stale_evidence"][0]["evidence_type"], "lint_passed")

    def test_verify_allows_non_code_bound_evidence_across_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "evidence.jsonl"
            now = datetime.now(timezone.utc).isoformat()
            _write_entries(
                log,
                [
                    {
                        "timestamp": now,
                        "evidence_type": "jira_story_read",
                        "status": "PASS",
                        "tool": "jira_cli",
                        "summary": "read before edit",
                        "workspace_fingerprint": "before-edit-fp",
                    },
                    {
                        "timestamp": now,
                        "evidence_type": "lint_passed",
                        "status": "PASS",
                        "tool": "quality_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "after-edit-fp",
                    },
                    {
                        "timestamp": now,
                        "evidence_type": "tests_passed",
                        "status": "PASS",
                        "tool": "quality_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "after-edit-fp",
                    },
                    {
                        "timestamp": now,
                        "evidence_type": "k8s_manifest_validated",
                        "status": "PASS",
                        "tool": "quality_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "after-edit-fp",
                    },
                    {
                        "timestamp": now,
                        "evidence_type": "bamboo_status_checked",
                        "status": "PASS",
                        "tool": "bamboo_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "after-edit-fp",
                    },
                    {
                        "timestamp": now,
                        "evidence_type": "jira_comment_posted",
                        "status": "PASS",
                        "tool": "jira_cli",
                        "summary": "ok",
                        "workspace_fingerprint": "after-edit-fp",
                    },
                ],
            )
            code, report = verify("story_execution", evidence_log=log, workspace_fingerprint="after-edit-fp")
            self.assertEqual(code, 0)
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["passed_count"], 6)

    def test_verify_blocks_on_expired_or_failed_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "evidence.jsonl"
            old_ts = (datetime.now(timezone.utc) - timedelta(minutes=120)).isoformat()
            now_ts = datetime.now(timezone.utc).isoformat()
            _write_entries(
                log,
                [
                    {
                        "timestamp": old_ts,
                        "evidence_type": "lint_passed",
                        "status": "PASS",
                        "workspace_fingerprint": "fp-1",
                    },
                    {
                        "timestamp": now_ts,
                        "evidence_type": "tests_passed",
                        "status": "FAIL",
                        "workspace_fingerprint": "fp-1",
                        "details": {"reason": "1 failed"},
                    },
                    {
                        "timestamp": now_ts,
                        "evidence_type": "k8s_manifest_validated",
                        "status": "PASS",
                        "workspace_fingerprint": "fp-1",
                    },
                ],
            )
            code, report = verify("code_review", evidence_log=log, workspace_fingerprint="fp-1")
            self.assertEqual(code, 2)
            self.assertEqual(report["missing_evidence"], ["lint_passed"])
            self.assertEqual(len(report["failed_evidence"]), 1)
            self.assertEqual(report["failed_evidence"][0]["evidence_type"], "tests_passed")

    def test_verify_unknown_task_returns_error(self):
        code, report = verify("nonexistent_task", workspace_fingerprint="fp-1")
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "ERROR")

    def test_format_markdown_summary_pass_and_blocked(self):
        pass_md = format_markdown_summary(
            0,
            {
                "status": "PASS",
                "task_type": "code_review",
                "workspace_fingerprint": "abc123",
                "passed_count": 1,
                "required_count": 1,
                "evidence": [
                    {
                        "evidence_type": "lint_passed",
                        "tool": "quality_cli:builtin-ast-linter",
                        "summary": "Lint .: 0 issue(s)",
                        "timestamp": "2026-12-28T10:00:00+00:00",
                    }
                ],
            },
        )
        self.assertIn("Evidence Policy Gate — `PASS`", pass_md)
        self.assertIn("`lint_passed`", pass_md)
        self.assertIn("`abc123`", pass_md)

        blocked_md = format_markdown_summary(
            2,
            {
                "status": "BLOCKED",
                "task_type": "code_review",
                "workspace_fingerprint": "def456",
                "passed_count": 0,
                "required_count": 1,
                "missing_evidence": ["tests_passed"],
                "failed_evidence": [],
                "stale_evidence": [],
            },
        )
        self.assertIn("Evidence Policy Gate — `BLOCKED`", blocked_md)
        self.assertIn("### Missing Evidence", blocked_md)
        self.assertIn("`tests_passed`", blocked_md)


if __name__ == "__main__":
    unittest.main()
