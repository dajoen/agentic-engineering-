#!/usr/bin/env python3
"""
Curated, zero-dependency MCP (Model Context Protocol) stdio server.

Exposes the exact same pre-filtered, evidence-logging backend used by the local CLI tools
over standard JSON-RPC 2.0 stdio transport (MCP). Demonstrates two core principles:
  1. Small, curated tool surface (5 focused tools — avoids MCP schema bloat)
  2. Server-side pre-filtering + automatic evidence logging to .evidence/evidence_log.jsonl
"""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hooks.verify_evidence import verify  # noqa: E402
from tools import docs_cli, github_actions_cli, github_issues_cli, quality_cli  # noqa: E402
from tools.common import record_evidence  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {
    "name": "agentic-devops-curated-mcp",
    "version": "1.0.0",
}

TOOLS_SPEC = [
    {
        "name": "get_github_issue",
        "description": "Fetch a single GitHub Issue as compact JSON and record github_issue_read evidence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "number": {"type": "integer", "description": "GitHub Issue number (e.g. 2 or 142)"},
                "repo": {"type": "string", "description": "Optional owner/repo override"},
            },
            "required": ["number"],
        },
    },
    {
        "name": "read_adr",
        "description": "Read a local Architecture Decision Record (ADR) from docs/ and record docs_adr_checked.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "ADR identifier, e.g. ADR-301"},
            },
            "required": ["id"],
        },
    },
    {
        "name": "validate_k8s_manifest",
        "description": "Structurally validate a Kubernetes YAML manifest against ADR-301 and log evidence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Repo-relative manifest path (e.g. k8s/deployment.yaml)"},
                "record": {"type": "boolean", "description": "Record evidence to .evidence/ (default: true)"},
            },
            "required": ["file"],
        },
    },
    {
        "name": "get_ci_error_logs",
        "description": "Fetch pre-filtered GitHub Actions error lines (max 15 lines) to prevent log token bloat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "integer", "description": "GitHub Actions workflow run ID"},
                "errors_only": {"type": "boolean", "description": "Return only filtered error lines (default: true)"},
                "repo": {"type": "string", "description": "Optional owner/repo override"},
            },
            "required": ["run_id"],
        },
    },
    {
        "name": "verify_evidence_gate",
        "description": "Evaluate the 'No Evidence, No Done' Policy Gate for a task type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_type": {
                    "type": "string",
                    "description": "Task policy from policies/evidence-policy.yaml (default: github_story_execution)",
                }
            },
        },
    },
]


def _is_strict_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_optional_repo(arguments: dict) -> tuple[str | None, str | None]:
    if "repo" not in arguments:
        return None, None
    repo = arguments["repo"]
    if not isinstance(repo, str) or not repo.strip():
        return None, "'repo' must be a non-empty string"
    return repo.strip(), None


_ALLOWED_MANIFEST_SUFFIXES = {".yaml", ".yml"}


def _resolve_repo_file(raw_path: str) -> tuple[Path | None, str | None]:
    """Resolve a repo-relative YAML manifest path strictly inside ROOT."""
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return None, f"Absolute path is not permitted (use a repo-relative YAML path): {raw_path}"
    root_resolved = ROOT.resolve()
    resolved = (root_resolved / candidate).resolve()
    if not resolved.is_relative_to(root_resolved):
        return None, f"Path outside repository root is not permitted: {raw_path}"
    rel = resolved.relative_to(root_resolved)
    if any(part.startswith(".") for part in rel.parts):
        return None, f"Hidden files and dotfiles are not permitted: {raw_path}"
    if resolved.suffix.lower() not in _ALLOWED_MANIFEST_SUFFIXES:
        return None, f"Only .yaml/.yml manifest files are permitted: {raw_path}"
    return resolved, None


def _capture_cli_json(func, args) -> tuple[dict, bool]:
    buf = io.StringIO()
    is_error = False
    try:
        with redirect_stdout(buf):
            func(args)
    except SystemExit as exc:
        is_error = exc.code not in (0, None)
    except RuntimeError as exc:
        return {"error": str(exc)}, True

    raw = buf.getvalue().strip()
    if not raw:
        return {"ok": not is_error}, is_error
    try:
        return json.loads(raw), is_error
    except json.JSONDecodeError:
        return {"output": raw}, is_error


def _call_tool(name: str, arguments: dict) -> tuple[dict, bool]:
    if not isinstance(arguments, dict):
        return {"error": "'arguments' must be a JSON object"}, True

    if name == "get_github_issue":
        number = arguments.get("number")
        if not _is_strict_int(number) or number <= 0:
            return {"error": "'number' must be a positive integer"}, True
        repo, repo_error = _validate_optional_repo(arguments)
        if repo_error is not None:
            return {"error": repo_error}, True
        return _capture_cli_json(
            github_issues_cli.cmd_get,
            SimpleNamespace(number=number, repo=repo),
        )

    if name == "read_adr":
        adr_id = arguments.get("id")
        if not isinstance(adr_id, str) or not adr_id.strip():
            return {"error": "'id' must be a non-empty string"}, True
        return _capture_cli_json(docs_cli.cmd_get, SimpleNamespace(id=adr_id, file=None))

    if name == "validate_k8s_manifest":
        file_path = arguments.get("file")
        if not isinstance(file_path, str) or not file_path.strip():
            return {"error": "'file' must be a non-empty string"}, True
        record = arguments.get("record", True)
        if not isinstance(record, bool):
            return {"error": "'record' must be a boolean"}, True
        target, path_error = _resolve_repo_file(file_path)
        if path_error is not None:
            return {"error": path_error}, True
        if not target.is_file():
            return {"error": f"Manifest not found: {file_path}"}, True
        try:
            manifest_text = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return {"error": f"Unable to read manifest as UTF-8 text ({file_path}): {exc}"}, True
        violations = quality_cli.validate_k8s_manifest(manifest_text)
        status = "PASS" if not violations else "FAIL"
        if record:
            record_evidence(
                "k8s_manifest_validated",
                status,
                "mcp:k8s-validator",
                f"K8s validation {file_path}: {len(violations)} violation(s)",
                {"file": file_path, "violations": violations},
            )
        return (
            {"check": "validate-k8s", "file": file_path, "status": status, "violations": violations},
            status != "PASS",
        )

    if name == "get_ci_error_logs":
        run_id = arguments.get("run_id")
        if not _is_strict_int(run_id) or run_id <= 0:
            return {"error": "'run_id' must be a positive integer"}, True
        errors_only = arguments.get("errors_only", True)
        if not isinstance(errors_only, bool):
            return {"error": "'errors_only' must be a boolean"}, True
        repo, repo_error = _validate_optional_repo(arguments)
        if repo_error is not None:
            return {"error": repo_error}, True
        return _capture_cli_json(
            github_actions_cli.cmd_logs,
            SimpleNamespace(run_id=run_id, errors_only=errors_only, repo=repo),
        )

    if name == "verify_evidence_gate":
        if "task_type" not in arguments:
            task_type = "github_story_execution"
        else:
            task_type = arguments["task_type"]
            if not isinstance(task_type, str) or not task_type.strip():
                return {"error": "'task_type' must be a non-empty string"}, True
        code, report = verify(task_type)
        return report, code != 0

    return {"error": f"Unknown tool: {name}"}, True


def handle_message(msg) -> dict | None:
    """Process a single JSON-RPC 2.0 MCP request and return a response dict (or None for notifications)."""
    if not isinstance(msg, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid Request: JSON-RPC message must be an object"},
        }

    method = msg.get("method")
    msg_id = msg.get("id")
    if "params" not in msg:
        params = {}
    else:
        params = msg["params"]
        if not isinstance(params, dict):
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": "Invalid params: expected JSON object"},
            }

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS_SPEC}}

    if method == "tools/call":
        tool_name = params.get("name")
        if not isinstance(tool_name, str) or not tool_name:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": "Invalid params: 'name' must be a non-empty string"},
            }
        if "arguments" not in params:
            arguments = {}
        else:
            arguments = params["arguments"]
            if not isinstance(arguments, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": "Invalid params: 'arguments' must be a JSON object"},
                }
        data, is_error = _call_tool(tool_name, arguments)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(data, indent=2, ensure_ascii=False)}],
                "isError": is_error,
            },
        }

    if msg_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(stdin=None, stdout=None):
    """Serve line-delimited JSON-RPC 2.0 MCP messages over stdio."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write(json.dumps(err_resp, ensure_ascii=False) + "\n")
            out_stream.flush()
            continue

        resp = handle_message(msg)
        if resp is not None:
            out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out_stream.flush()


if __name__ == "__main__":
    serve_stdio()
