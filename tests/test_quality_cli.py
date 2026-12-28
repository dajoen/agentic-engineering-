"""Unit tests voor tools/quality_cli.py (YAML parser, K8s validator & linter)."""
import tempfile
import unittest
from pathlib import Path

from tools.common import ROOT
from tools.quality_cli import builtin_python_lint, parse_yaml_documents, validate_k8s_manifest


VALID_BASE = """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sample-api
spec:
  template:
    spec:
      securityContext:
        runAsNonRoot: true
      containers:
        - name: api
          image: registry.intern.bedrijf.nl:5000/devops/sample-api:1.2.3
          resources:
            requests:
              cpu: "100m"
            limits:
              cpu: "500m"
          livenessProbe:
            httpGet:
              path: /healthz
              port: 8080
          readinessProbe:
            httpGet:
              path: /readyz
              port: 8080
"""


class TestQualityCli(unittest.TestCase):
    def test_valid_repo_deployment_passes(self):
        content = (ROOT / "k8s" / "deployment.yaml").read_text(encoding="utf-8")
        self.assertEqual(validate_k8s_manifest(content), [])

    def test_broken_demo_deployment_fails_with_expected_violations(self):
        content = (ROOT / "k8s" / "deployment-broken-demo.yaml").read_text(encoding="utf-8")
        violations = validate_k8s_manifest(content)
        self.assertGreaterEqual(len(violations), 6)
        joined = "\n".join(violations)
        self.assertIn("livenessProbe", joined)
        self.assertIn("readinessProbe", joined)
        self.assertIn("resources.limits", joined)
        self.assertIn("resources.requests", joined)
        self.assertIn("runAsNonRoot", joined)
        self.assertIn(":latest", joined)

    def test_rejects_invalid_yaml_syntax(self):
        broken_yaml = "apiVersion: apps/v1\nkind: Deployment\nnot a valid mapping line\n"
        violations = validate_k8s_manifest(broken_yaml)
        self.assertEqual(len(violations), 1)
        self.assertIn("Ongeldige YAML-syntax", violations[0])

    def test_rejects_missing_metadata_name(self):
        manifest = VALID_BASE.replace("  name: sample-api\n", "  namespace: payments\n")
        violations = validate_k8s_manifest(manifest)
        self.assertIn("metadata.name ontbreekt", violations)

    def test_rejects_untagged_image_even_with_registry_port(self):
        manifest = VALID_BASE.replace("sample-api:1.2.3", "sample-api")
        violations = validate_k8s_manifest(manifest)
        self.assertTrue(any("geen expliciete tag" in v for v in violations))

    def test_allows_sha256_digest_pinned_image(self):
        manifest = VALID_BASE.replace(
            "sample-api:1.2.3",
            "sample-api@sha256:0123456789abcdef0123456789abcdef",
        )
        self.assertEqual(validate_k8s_manifest(manifest), [])

    def test_rejects_container_override_run_as_non_root_false(self):
        manifest = VALID_BASE + "          securityContext:\n            runAsNonRoot: false\n"
        violations = validate_k8s_manifest(manifest)
        self.assertTrue(any("runAsNonRoot" in v for v in violations))

    def test_enforces_checks_on_every_container_in_multi_container_pod(self):
        multi = (
            VALID_BASE
            + "        - name: sidecar\n"
            + "          image: registry.intern/sidecar:2.0.0\n"
        )
        violations = validate_k8s_manifest(multi)
        self.assertTrue(any("sidecar" in v and "readinessProbe" in v for v in violations))
        self.assertTrue(any("sidecar" in v and "resources.limits" in v for v in violations))

    def test_yaml_parser_preserves_hash_in_quoted_strings(self):
        docs = parse_yaml_documents('note: "value # not a comment" # real comment\n')
        self.assertEqual(docs[0]["note"], "value # not a comment")

    def test_builtin_python_lint_catches_issues(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.py"
            bad.write_text(
                "try:\n    x = 1  \nexcept:\n    pass\n" + f"y = '{'a' * 125}'\n",
                encoding="utf-8",
            )
            issues = builtin_python_lint(bad)
            joined = "\n".join(issues)
            self.assertIn("E722", joined)
            self.assertIn("W291", joined)
            self.assertIn("E501", joined)


if __name__ == "__main__":
    unittest.main()
