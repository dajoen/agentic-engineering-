"""Gedeelde utilities voor lokale DevOps CLI-tools (zero-dependency)."""
import json
import os
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_DATA_DIR = ROOT / "demo_data"
EVIDENCE_DIR = ROOT / ".evidence"
EVIDENCE_LOG = EVIDENCE_DIR / "evidence_log.jsonl"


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


def record_evidence(evidence_type: str, status: str, tool: str, summary: str, details: dict | None = None):
    """Legt een gestructureerd bewijsstuk vast voor de policy gate."""
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evidence_type": evidence_type,
        "status": status,  # PASS of FAIL
        "tool": tool,
        "summary": summary,
        "details": details or {},
    }
    with EVIDENCE_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def clear_evidence():
    if EVIDENCE_LOG.exists():
        EVIDENCE_LOG.unlink()


def load_demo_json(filename: str) -> dict:
    path = DEMO_DATA_DIR / filename
    return json.loads(path.read_text(encoding="utf-8"))


def save_demo_json(filename: str, data: dict):
    path = DEMO_DATA_DIR / filename
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def http_json(url: str, token: str, method: str = "GET", payload: dict | None = None) -> dict:
    """Lichtgewicht REST-client voor live interne endpoints (zonder pip packages)."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {"ok": True}
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} op {url}: {exc.read().decode('utf-8', errors='ignore')}") from exc


def emit_json(data: dict):
    """Print compacte JSON-output voor laag tokenverbruik in de LLM-context."""
    print(json.dumps(data, indent=2, ensure_ascii=False))
