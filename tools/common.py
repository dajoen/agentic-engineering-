"""Gedeelde utilities voor lokale DevOps CLI-tools (zero-dependency)."""
import base64
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_DATA_DIR = ROOT / "demo_data"
EVIDENCE_DIR = ROOT / ".evidence"
EVIDENCE_LOG = EVIDENCE_DIR / "evidence_log.jsonl"
DEMO_STATE_DIR = EVIDENCE_DIR / "demo_state"

_FINGERPRINT_DIRS = ("demo_app", "k8s", "tests", "tools", "hooks", "policies")
_FINGERPRINT_IGNORED_PARTS = {".git", ".evidence", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "venv"}


def _load_dotenv():
    """Laadt optionele .env uit de repo-root zonder externe dependencies."""
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


_load_dotenv()


def is_demo_mode() -> bool:
    return os.getenv("DEMO_MODE", "true").lower() in ("1", "true", "yes")


def require_env(name: str) -> str:
    """Haalt een verplichte environment variable op met een duidelijke foutmelding."""
    val = os.getenv(name, "").strip()
    if not val:
        raise RuntimeError(f"Verplichte omgevingsvariabele '{name}' ontbreekt (of zet DEMO_MODE=true).")
    return val


def compute_workspace_fingerprint(root: Path = ROOT) -> str:
    """
    Berekent een deterministische SHA-256 fingerprint van de relevante code & manifests.
    Zo vervalt eerder lokaal bewijs (lint/test/k8s) direct zodra een bestand wordt aangepast.
    """
    hasher = hashlib.sha256()

    git_dir = root / ".git"
    if git_dir.exists():
        try:
            head = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            if head.returncode == 0:
                hasher.update(b"HEAD:" + head.stdout.strip().encode("utf-8") + b"\n")
        except OSError:
            pass

    files: list[Path] = []
    for rel_dir in _FINGERPRINT_DIRS:
        base = root / rel_dir
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if any(part in _FINGERPRINT_IGNORED_PARTS for part in path.parts):
                continue
            if path.suffix in (".pyc", ".pyo"):
                continue
            files.append(path)

    for path in files:
        rel = path.relative_to(root).as_posix()
        hasher.update(rel.encode("utf-8") + b"\x00")
        hasher.update(path.read_bytes())
        hasher.update(b"\x00")

    return hasher.hexdigest()[:16]


def record_evidence(evidence_type: str, status: str, tool: str, summary: str, details: dict | None = None):
    """Legt een gestructureerd bewijsstuk vast voor de policy gate."""
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evidence_type": evidence_type,
        "status": status,  # PASS of FAIL
        "tool": tool,
        "summary": summary,
        "workspace_fingerprint": compute_workspace_fingerprint(),
        "details": details or {},
    }
    with EVIDENCE_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def clear_evidence():
    if EVIDENCE_LOG.exists():
        EVIDENCE_LOG.unlink()


def clear_demo_state():
    """Verwijdert tijdelijke demo-mutaties zodat demo_data/ in Git schoon blijft."""
    if DEMO_STATE_DIR.exists():
        for path in DEMO_STATE_DIR.glob("*.json"):
            path.unlink()


def load_demo_json(filename: str) -> dict:
    state_path = DEMO_STATE_DIR / filename
    if state_path.is_file():
        return json.loads(state_path.read_text(encoding="utf-8"))
    path = DEMO_DATA_DIR / filename
    return json.loads(path.read_text(encoding="utf-8"))


def save_demo_json(filename: str, data: dict):
    """Schrijft demo-wijzigingen naar .evidence/demo_state/ in plaats van tracked demo_data/."""
    DEMO_STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_path = DEMO_STATE_DIR / filename
    state_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build_auth_header(token: str, username: str | None = None) -> str:
    """Gebruikt Basic Auth als username is gezet (bijv. Jira Cloud), anders Bearer PAT."""
    if username:
        encoded = base64.b64encode(f"{username}:{token}".encode("utf-8")).decode("ascii")
        return f"Basic {encoded}"
    return f"Bearer {token}"


def http_request(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict | None = None,
    username: str | None = None,
    accept: str = "application/json",
    timeout: int = 15,
) -> str:
    """Lichtgewicht HTTP-client voor live interne endpoints (zonder pip packages)."""
    headers = {
        "Authorization": build_auth_header(token, username=username),
        "Accept": accept,
    }
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body_err = exc.read().decode("utf-8", errors="ignore")[:500]
        raise RuntimeError(f"HTTP {exc.code} op {url}: {body_err}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Verbindingsfout op {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError(f"Timeout op {url}") from exc


def http_json(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict | None = None,
    username: str | None = None,
) -> dict:
    """Voert een JSON REST-aanroep uit en parseert het antwoord veilig."""
    raw = http_request(url, token, method=method, payload=payload, username=username, accept="application/json")
    if not raw.strip():
        return {"ok": True}
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Ongeldig JSON-antwoord van {url}: {raw[:200]}") from exc


def emit_json(data: dict):
    """Print compacte JSON-output voor laag tokenverbruik in de LLM-context."""
    print(json.dumps(data, indent=2, ensure_ascii=False))


def run_cli(func, args):
    """Voert een CLI-commando uit en vangt fouten af als compacte JSON (exit 1)."""
    try:
        func(args)
    except RuntimeError as exc:
        emit_json({"error": str(exc)})
        sys.exit(1)
