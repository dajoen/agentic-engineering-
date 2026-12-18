#!/usr/bin/env python3
"""
Lokale Quality Gate CLI:
- Python linting (gebruikt ruff indien aanwezig, anders ingebouwde AST/style linter)
- Python unit tests (unittest / pytest)
- Kubernetes manifest validatie (probes, limits, non-root, geen :latest)
Schrijft automatisch bewijs naar .evidence/evidence_log.jsonl.
"""
import argparse
import ast
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import ROOT, emit_json, record_evidence


def builtin_python_lint(target: Path) -> list[str]:
    """Zero-dependency Python syntax & style check als fallback wanneer ruff niet geïnstalleerd is."""
    issues = []
    files = [target] if target.is_file() else sorted(target.rglob("*.py"))
    for py_file in files:
        source = py_file.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(py_file))
        except SyntaxError as exc:
            issues.append(f"{py_file}:{exc.lineno}: SyntaxError: {exc.msg}")
            continue

        # Check op bare except & print-debugging of te lange regels (>120)
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                issues.append(f"{py_file}:{node.lineno}: E722 Gebruik geen bare 'except:'")
        for idx, line in enumerate(source.splitlines(), start=1):
            if len(line) > 120:
                issues.append(f"{py_file}:{idx}: E501 Regel langer dan 120 tekens ({len(line)})")
            if line.endswith(" ") or line.endswith("\t"):
                issues.append(f"{py_file}:{idx}: W291 Trailing whitespace")
    return issues


def cmd_lint(args):
    target = Path(args.path)
    if not target.exists():
        emit_json({"error": f"Pad niet gevonden: {target}"})
        sys.exit(1)

    if shutil.which("ruff"):
        proc = subprocess.run(["ruff", "check", str(target)], capture_output=True, text=True, check=False)
        combined = (proc.stdout + "\n" + proc.stderr).splitlines()
        issues = [l for l in combined if l.strip()] if proc.returncode != 0 else []
        engine = "ruff"
        status = "PASS" if proc.returncode == 0 and not issues else "FAIL"
    else:
        issues = builtin_python_lint(target)
        engine = "builtin-ast-linter"
        status = "PASS" if not issues else "FAIL"

    record_evidence(
        "lint_passed",
        status,
        f"quality_cli:{engine}",
        f"Lint {target}: {len(issues)} issue(s)",
        {"issues": issues},
    )
    emit_json({"check": "lint", "engine": engine, "path": str(target), "status": status, "issues": issues})
    sys.exit(0 if status == "PASS" else 1)


def cmd_test(args):
    target = Path(args.path)
    if not target.exists():
        emit_json({"error": f"Testpad niet gevonden: {target}"})
        sys.exit(1)

    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(target.resolve()), "-v"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    output_lines = (proc.stdout + "\n" + proc.stderr).strip().splitlines()
    summary_tail = output_lines[-8:] if output_lines else []
    ran_zero = any("Ran 0 tests" in line for line in output_lines)
    status = "PASS" if proc.returncode == 0 and not ran_zero else "FAIL"

    record_evidence(
        "tests_passed",
        status,
        "quality_cli:unittest",
        f"Tests in {target}: {status}",
        {"tail": summary_tail},
    )
    emit_json({"check": "tests", "path": str(target), "status": status, "summary_lines": summary_tail})
    sys.exit(0 if status == "PASS" else 1)


def cmd_validate_k8s(args):
    manifest = Path(args.file)
    if not manifest.exists():
        emit_json({"error": f"Manifest niet gevonden: {manifest}"})
        sys.exit(1)

    raw_content = manifest.read_text(encoding="utf-8")
    content = "\n".join(line.split("#", 1)[0] for line in raw_content.splitlines())
    violations = []

    required_tokens = [
        ("apiVersion:", "apiVersion ontbreekt"),
        ("kind:", "kind ontbreekt"),
        ("livenessProbe:", "livenessProbe ontbreekt (vereist per ADR-301)"),
        ("readinessProbe:", "readinessProbe ontbreekt (vereist per ADR-301)"),
        ("limits:", "resources.limits ontbreekt"),
        ("requests:", "resources.requests ontbreekt"),
        ("runAsNonRoot: true", "securityContext.runAsNonRoot: true ontbreekt"),
    ]
    for token, msg in required_tokens:
        if token not in content:
            violations.append(msg)

    if ":latest" in content:
        violations.append("Container image gebruikt ':latest' — pin altijd een specifieke tag")

    status = "PASS" if not violations else "FAIL"
    record_evidence(
        "k8s_manifest_validated",
        status,
        "quality_cli:k8s-validator",
        f"K8s validatie {manifest}: {len(violations)} bevinding(en)",
        {"violations": violations},
    )
    emit_json({"check": "validate-k8s", "file": str(manifest), "status": status, "violations": violations})
    sys.exit(0 if status == "PASS" else 1)


def main():
    parser = argparse.ArgumentParser(description="Lokale Quality & Validation CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_l = sub.add_parser("lint")
    p_l.add_argument("--path", default="demo_app")
    p_l.set_defaults(func=cmd_lint)

    p_t = sub.add_parser("test")
    p_t.add_argument("--path", default="tests")
    p_t.set_defaults(func=cmd_test)

    p_k = sub.add_parser("validate-k8s")
    p_k.add_argument("--file", default="k8s/deployment.yaml")
    p_k.set_defaults(func=cmd_validate_k8s)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
