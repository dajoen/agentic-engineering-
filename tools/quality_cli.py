#!/usr/bin/env python3
"""
Lokale Quality Gate CLI:
- Python linting (gebruikt ruff indien aanwezig, anders ingebouwde AST/style linter)
- Python unit tests (unittest)
- Gestructureerde Kubernetes YAML manifest-validatie (syntax, probes, limits, non-root, pinned image tags)
Schrijft automatisch bewijs naar .evidence/evidence_log.jsonl.
"""
import argparse
import ast
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import ROOT, emit_json, record_evidence

WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "ReplicaSet", "Job", "CronJob", "Pod"}


def _resolve_path(raw_path: str) -> Path:
    candidate = Path(raw_path)
    if candidate.exists():
        return candidate
    rooted = ROOT / raw_path
    if rooted.exists():
        return rooted
    return candidate


# ---------------------------------------------------------------------------
# Zero-dependency gestructureerde YAML-parser voor Kubernetes manifests
# ---------------------------------------------------------------------------


@dataclass
class _YamlLine:
    lineno: int
    indent: int
    text: str


def _strip_yaml_comment(raw_line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(raw_line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or raw_line[idx - 1].isspace():
                return raw_line[:idx].rstrip()
    return raw_line.rstrip()


def _split_key_value(text: str) -> tuple[str, str] | None:
    """Splitst 'key: value' volgens YAML-regels (':' aan het eind of gevolgd door witruimte)."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(text):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == ":" and not in_single and not in_double:
            if idx + 1 == len(text) or text[idx + 1].isspace():
                key = text[:idx].strip()
                if not key:
                    return None
                if len(key) >= 2 and key[0] == key[-1] and key[0] in ("'", '"'):
                    key = key[1:-1]
                return key, text[idx + 1 :].strip()
    return None


def _parse_scalar(value: str):
    if value == "":
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    if value[0] in ("{", "["):
        try:
            return json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Ongeldige inline flow-structuur: {value}") from exc
    low = value.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "~"):
        return None
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def _parse_block(lines: list[_YamlLine], pos: int, expected_indent: int):
    cur = lines[pos]
    if cur.indent < expected_indent:
        raise ValueError(f"Onverwachte indentatie op regel {cur.lineno}")
    if cur.text == "-" or cur.text.startswith("- "):
        return _parse_list(lines, pos, cur.indent)
    return _parse_map(lines, pos, cur.indent)


def _parse_list(lines: list[_YamlLine], pos: int, list_indent: int):
    items = []
    while pos < len(lines) and lines[pos].indent == list_indent:
        cur = lines[pos]
        if not (cur.text == "-" or cur.text.startswith("- ")):
            break
        rest = cur.text[1:].strip()
        pos += 1
        if not rest:
            if pos < len(lines) and lines[pos].indent > list_indent:
                item, pos = _parse_block(lines, pos, list_indent + 1)
            else:
                item = None
            items.append(item)
            continue

        kv = _split_key_value(rest)
        if kv is not None:
            key, raw_val = kv
            entry = {}
            if raw_val == "":
                if pos < len(lines) and lines[pos].indent > list_indent:
                    val, pos = _parse_block(lines, pos, list_indent + 1)
                else:
                    val = None
            else:
                val = _parse_scalar(raw_val)
            entry[key] = val

            if pos < len(lines) and lines[pos].indent > list_indent:
                extra, pos = _parse_map(lines, pos, lines[pos].indent)
                entry.update(extra)
            items.append(entry)
        else:
            items.append(_parse_scalar(rest))
    return items, pos


def _parse_map(lines: list[_YamlLine], pos: int, map_indent: int):
    mapping = {}
    while pos < len(lines) and lines[pos].indent == map_indent:
        cur = lines[pos]
        if cur.text == "-" or cur.text.startswith("- "):
            break
        kv = _split_key_value(cur.text)
        if kv is None:
            raise ValueError(f"Ongeldige YAML mapping op regel {cur.lineno}: '{cur.text}'")
        key, raw_val = kv
        pos += 1
        if raw_val == "":
            if pos < len(lines) and lines[pos].indent > map_indent:
                val, pos = _parse_block(lines, pos, map_indent + 1)
            else:
                val = None
        else:
            val = _parse_scalar(raw_val)
        mapping[key] = val
    return mapping, pos


def parse_yaml_documents(raw_content: str) -> list:
    """Parseert één of meerdere YAML-documenten zonder externe packages."""
    doc_chunks: list[list[_YamlLine]] = []
    current_chunk: list[_YamlLine] = []

    for lineno, raw_line in enumerate(raw_content.splitlines(), start=1):
        cleaned = _strip_yaml_comment(raw_line)
        stripped = cleaned.strip()
        if not stripped:
            continue
        leading = cleaned[: len(cleaned) - len(cleaned.lstrip())]
        if "\t" in leading:
            raise ValueError(f"Tab-indentatie is niet toegestaan in YAML (regel {lineno})")
        if stripped == "---":
            if current_chunk:
                doc_chunks.append(current_chunk)
                current_chunk = []
            continue
        if stripped == "...":
            if current_chunk:
                doc_chunks.append(current_chunk)
                current_chunk = []
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        current_chunk.append(_YamlLine(lineno=lineno, indent=indent, text=stripped))

    if current_chunk:
        doc_chunks.append(current_chunk)

    docs = []
    for chunk in doc_chunks:
        root_indent = chunk[0].indent
        parsed, pos = _parse_block(chunk, 0, root_indent)
        if pos < len(chunk):
            raise ValueError(f"Onverwachte YAML-structuur op regel {chunk[pos].lineno}: '{chunk[pos].text}'")
        docs.append(parsed)
    return docs


def _validate_image_tag(image) -> str | None:
    if not isinstance(image, str) or not image.strip():
        return "container image ontbreekt"
    img = image.strip()
    if "@sha256:" in img:
        return None
    last_segment = img.rsplit("/", 1)[-1]
    if ":" not in last_segment:
        return f"image '{img}' heeft geen expliciete tag (voorkom impliciete ':latest')"
    tag = last_segment.rsplit(":", 1)[1].strip()
    if not tag or tag.lower() == "latest":
        return "Container image gebruikt ':latest' — pin altijd een specifieke tag"
    return None


def _extract_pod_spec(kind: str, spec: dict) -> dict | None:
    if kind == "Pod":
        return spec
    if kind == "CronJob":
        job_tmpl = spec.get("jobTemplate")
        if not isinstance(job_tmpl, dict):
            return None
        job_spec = job_tmpl.get("spec")
        if not isinstance(job_spec, dict):
            return None
        tmpl = job_spec.get("template")
        return tmpl.get("spec") if isinstance(tmpl, dict) else None
    tmpl = spec.get("template")
    return tmpl.get("spec") if isinstance(tmpl, dict) else None


def validate_k8s_manifest(raw_content: str) -> list[str]:
    """Valideert Kubernetes manifest(s) structureel op YAML-syntax en ADR-301 baseline."""
    try:
        docs = parse_yaml_documents(raw_content)
    except ValueError as exc:
        return [f"Ongeldige YAML-syntax: {exc}"]

    if not docs:
        return ["Manifest is leeg of bevat geen geldig YAML-document"]

    violations: list[str] = []
    multi = len(docs) > 1

    for idx, doc in enumerate(docs, start=1):
        prefix = f"[doc {idx}] " if multi else ""
        if not isinstance(doc, dict):
            violations.append(f"{prefix}Root van YAML-document moet een mapping zijn")
            continue

        api_version = doc.get("apiVersion")
        if not isinstance(api_version, str) or not api_version.strip():
            violations.append(f"{prefix}apiVersion ontbreekt")

        kind = doc.get("kind")
        if not isinstance(kind, str) or not kind.strip():
            violations.append(f"{prefix}kind ontbreekt")

        metadata = doc.get("metadata")
        if not isinstance(metadata, dict) or not isinstance(metadata.get("name"), str) or not metadata["name"].strip():
            violations.append(f"{prefix}metadata.name ontbreekt")

        spec = doc.get("spec")
        if not isinstance(spec, dict):
            violations.append(f"{prefix}spec ontbreekt")
            continue

        if kind not in WORKLOAD_KINDS:
            continue

        pod_spec = _extract_pod_spec(kind, spec)
        if not isinstance(pod_spec, dict):
            violations.append(f"{prefix}spec.template.spec ontbreekt")
            continue

        containers = pod_spec.get("containers")
        if not isinstance(containers, list) or not containers:
            violations.append(f"{prefix}spec.template.spec.containers ontbreekt of is leeg")
            continue

        pod_sc = pod_spec.get("securityContext")
        pod_non_root = pod_sc.get("runAsNonRoot") if isinstance(pod_sc, dict) else None

        for c_idx, container in enumerate(containers, start=1):
            if not isinstance(container, dict):
                violations.append(f"{prefix}Container #{c_idx} is geen geldige mapping")
                continue
            cname = container.get("name") or f"container-{c_idx}"
            c_prefix = f"{prefix}container '{cname}': " if len(containers) > 1 else prefix

            if not isinstance(container.get("livenessProbe"), dict) or not container["livenessProbe"]:
                violations.append(f"{c_prefix}livenessProbe ontbreekt (vereist per ADR-301)")
            if not isinstance(container.get("readinessProbe"), dict) or not container["readinessProbe"]:
                violations.append(f"{c_prefix}readinessProbe ontbreekt (vereist per ADR-301)")

            resources = container.get("resources")
            limits = resources.get("limits") if isinstance(resources, dict) else None
            requests = resources.get("requests") if isinstance(resources, dict) else None
            if not isinstance(limits, dict) or not limits:
                violations.append(f"{c_prefix}resources.limits ontbreekt")
            if not isinstance(requests, dict) or not requests:
                violations.append(f"{c_prefix}resources.requests ontbreekt")

            c_sc = container.get("securityContext")
            c_non_root = c_sc.get("runAsNonRoot") if isinstance(c_sc, dict) else None
            effective_non_root = c_non_root if c_non_root is not None else pod_non_root
            if effective_non_root is not True:
                violations.append(f"{c_prefix}securityContext.runAsNonRoot: true ontbreekt")

            img_err = _validate_image_tag(container.get("image"))
            if img_err:
                violations.append(f"{c_prefix}{img_err}")

    return violations


# ---------------------------------------------------------------------------
# Python linting & unit testing
# ---------------------------------------------------------------------------


def builtin_python_lint(target: Path) -> list[str]:
    """Zero-dependency Python syntax & style check als fallback wanneer ruff niet geïnstalleerd is."""
    issues = []
    files = [target] if target.is_file() else sorted(target.rglob("*.py"))
    for py_file in files:
        if any(part in (".git", ".venv", "venv", "__pycache__") for part in py_file.parts):
            continue
        source = py_file.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(py_file))
        except SyntaxError as exc:
            issues.append(f"{py_file}:{exc.lineno}: SyntaxError: {exc.msg}")
            continue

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
    target = _resolve_path(args.path)
    if not target.exists():
        emit_json({"error": f"Pad niet gevonden: {args.path}"})
        sys.exit(1)

    if shutil.which("ruff"):
        proc = subprocess.run(["ruff", "check", str(target)], capture_output=True, text=True, check=False)
        combined = (proc.stdout + "\n" + proc.stderr).splitlines()
        issues = [line for line in combined if line.strip()] if proc.returncode != 0 else []
        engine = "ruff"
        status = "PASS" if proc.returncode == 0 and not issues else "FAIL"
    else:
        issues = builtin_python_lint(target)
        engine = "builtin-ast-linter"
        status = "PASS" if not issues else "FAIL"

    if not args.no_evidence:
        record_evidence(
            "lint_passed",
            status,
            f"quality_cli:{engine}",
            f"Lint {args.path}: {len(issues)} issue(s)",
            {"path": str(args.path), "issues": issues},
        )
    emit_json({"check": "lint", "engine": engine, "path": str(args.path), "status": status, "issues": issues})
    sys.exit(0 if status == "PASS" else 1)


def cmd_test(args):
    target = _resolve_path(args.path)
    if not target.exists():
        emit_json({"error": f"Testpad niet gevonden: {args.path}"})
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

    if not args.no_evidence:
        record_evidence(
            "tests_passed",
            status,
            "quality_cli:unittest",
            f"Tests in {args.path}: {status}",
            {"path": str(args.path), "tail": summary_tail},
        )
    emit_json({"check": "tests", "path": str(args.path), "status": status, "summary_lines": summary_tail})
    sys.exit(0 if status == "PASS" else 1)


def cmd_validate_k8s(args):
    manifest = _resolve_path(args.file)
    if not manifest.exists():
        emit_json({"error": f"Manifest niet gevonden: {args.file}"})
        sys.exit(1)

    raw_content = manifest.read_text(encoding="utf-8")
    violations = validate_k8s_manifest(raw_content)

    status = "PASS" if not violations else "FAIL"
    if not args.no_evidence:
        record_evidence(
            "k8s_manifest_validated",
            status,
            "quality_cli:k8s-validator",
            f"K8s validatie {args.file}: {len(violations)} bevinding(en)",
            {"file": str(args.file), "violations": violations},
        )
    emit_json({"check": "validate-k8s", "file": str(args.file), "status": status, "violations": violations})
    sys.exit(0 if status == "PASS" else 1)


def main():
    parser = argparse.ArgumentParser(description="Lokale Quality & Validation CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_l = sub.add_parser("lint")
    p_l.add_argument("--path", default="demo_app")
    p_l.add_argument("--no-evidence", action="store_true", help="Log geen bewijs naar .evidence/")
    p_l.set_defaults(func=cmd_lint)

    p_t = sub.add_parser("test")
    p_t.add_argument("--path", default="tests")
    p_t.add_argument("--no-evidence", action="store_true", help="Log geen bewijs naar .evidence/")
    p_t.set_defaults(func=cmd_test)

    p_k = sub.add_parser("validate-k8s")
    p_k.add_argument("--file", default="k8s/deployment.yaml")
    p_k.add_argument("--no-evidence", action="store_true", help="Log geen bewijs naar .evidence/")
    p_k.set_defaults(func=cmd_validate_k8s)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
