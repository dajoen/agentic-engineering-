#!/usr/bin/env python3
"""Lokale Rancher & Kubernetes inspectie CLI (zonder MCP)."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import (
    emit_json,
    http_json,
    is_demo_mode,
    load_demo_json,
    record_evidence,
    require_env,
    run_cli,
)


def _run_kubectl_json(kubectl_args: list[str]) -> tuple[str, dict | None, str]:
    """Draait kubectl en parseert JSON veilig zonder ruwe stdout af te kappen."""
    try:
        proc = subprocess.run(
            ["kubectl", *kubectl_args, "-o", "json"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return "FAIL", None, "kubectl is niet geïnstalleerd of niet aanwezig in PATH"

    if proc.returncode != 0:
        return "FAIL", None, (proc.stderr or proc.stdout or "kubectl opdracht gefaald").strip()[:500]
    try:
        return "PASS", json.loads(proc.stdout), ""
    except json.JSONDecodeError as exc:
        return "FAIL", None, f"Kon kubectl JSON-output niet parsen: {exc}"


def _summarize_deployment(item: dict) -> dict:
    meta = item.get("metadata") or {}
    spec = item.get("spec") or {}
    status = item.get("status") or {}
    pod_spec = ((spec.get("template") or {}).get("spec") or {})
    containers = pod_spec.get("containers") or []
    desired = spec.get("replicas", 1)
    ready = status.get("readyReplicas", 0)
    images = [c.get("image") for c in containers if isinstance(c, dict) and c.get("image")]
    probes_ok = bool(containers) and all(
        isinstance(c, dict) and bool(c.get("livenessProbe")) and bool(c.get("readinessProbe"))
        for c in containers
    )
    return {
        "name": meta.get("name"),
        "namespace": meta.get("namespace"),
        "replicas_ready": f"{ready}/{desired}",
        "images": images,
        "probes_configured": probes_ok,
    }


def _summarize_pod(item: dict) -> dict:
    meta = item.get("metadata") or {}
    status = item.get("status") or {}
    c_statuses = status.get("containerStatuses") or []
    restarts = sum(int(cs.get("restartCount", 0)) for cs in c_statuses if isinstance(cs, dict))
    ready_count = sum(1 for cs in c_statuses if isinstance(cs, dict) and cs.get("ready"))
    return {
        "name": meta.get("name"),
        "namespace": meta.get("namespace"),
        "phase": status.get("phase"),
        "containers_ready": f"{ready_count}/{len(c_statuses)}",
        "restarts": restarts,
    }


def cmd_clusters(args):
    cluster_filter = args.cluster_id or os.getenv("RANCHER_CLUSTER_ID", "").strip() or None
    if is_demo_mode():
        db = load_demo_json("rancher_clusters.json")
        clusters = db["clusters"]
    else:
        base = require_env("RANCHER_BASE_URL").rstrip("/")
        token = require_env("RANCHER_API_TOKEN")
        raw = http_json(f"{base}/v3/clusters", token)
        clusters = [
            {
                "id": c.get("id"),
                "name": c.get("name"),
                "state": c.get("state"),
                "k8s_version": (c.get("version") or {}).get("gitVersion"),
            }
            for c in raw.get("data") or []
        ]
    if cluster_filter and args.cluster_id:
        clusters = [c for c in clusters if c.get("id") == cluster_filter]
    result = {"clusters": clusters, "default_cluster_id": cluster_filter}
    record_evidence(
        "rancher_cluster_inspected",
        "PASS",
        "rancher_k8s_cli",
        f"{len(clusters)} cluster(s) geïnspecteerd",
        details={"cluster_count": len(clusters)},
    )
    emit_json(result)


def cmd_workloads(args):
    if is_demo_mode():
        db = load_demo_json("rancher_clusters.json")
        workloads = [w for w in db["workloads"] if w["namespace"] == args.namespace]
        result = {"namespace": args.namespace, "workloads": workloads}
        status = "PASS"
    else:
        status, data, err = _run_kubectl_json(["get", "deployments", "-n", args.namespace])
        if status == "PASS" and data is not None:
            workloads = [_summarize_deployment(item) for item in data.get("items") or []]
            result = {"namespace": args.namespace, "workloads": workloads}
        else:
            result = {"namespace": args.namespace, "error": err}

    record_evidence(
        "rancher_cluster_inspected",
        status,
        "rancher_k8s_cli",
        f"Workloads in namespace '{args.namespace}' gecontroleerd",
        details={"namespace": args.namespace, "status": status},
    )
    emit_json(result)
    sys.exit(0 if status == "PASS" else 1)


def cmd_pods(args):
    if is_demo_mode():
        db = load_demo_json("rancher_clusters.json")
        pods = [p for p in db.get("pods", []) if p["namespace"] == args.namespace]
        result = {"namespace": args.namespace, "pods": pods}
        status = "PASS"
    else:
        status, data, err = _run_kubectl_json(["get", "pods", "-n", args.namespace])
        if status == "PASS" and data is not None:
            pods = [_summarize_pod(item) for item in data.get("items") or []]
            result = {"namespace": args.namespace, "pods": pods}
        else:
            result = {"namespace": args.namespace, "error": err}

    record_evidence(
        "rancher_cluster_inspected",
        status,
        "rancher_k8s_cli",
        f"Pods in namespace '{args.namespace}' gecontroleerd",
        details={"namespace": args.namespace, "status": status},
    )
    emit_json(result)
    sys.exit(0 if status == "PASS" else 1)


def cmd_inspect(args):
    if is_demo_mode():
        db = load_demo_json("rancher_clusters.json")
        match = next(
            (w for w in db["workloads"] if w["namespace"] == args.namespace and w["name"] == args.deployment),
            None,
        )
        if not match:
            emit_json({"error": f"Deployment {args.namespace}/{args.deployment} niet gevonden"})
            sys.exit(1)
        result = match
        status = "PASS"
    else:
        status, data, err = _run_kubectl_json(["get", "deployment", args.deployment, "-n", args.namespace])
        if status == "PASS" and data is not None:
            result = _summarize_deployment(data)
        else:
            result = {"namespace": args.namespace, "deployment": args.deployment, "error": err}

    record_evidence(
        "rancher_cluster_inspected",
        status,
        "rancher_k8s_cli",
        f"Deployment {args.deployment} geïnspecteerd",
        details={"namespace": args.namespace, "deployment": args.deployment, "status": status},
    )
    emit_json(result)
    sys.exit(0 if status == "PASS" else 1)


def main():
    parser = argparse.ArgumentParser(description="Lokale Rancher & Kubernetes CLI (No-MCP)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_c = sub.add_parser("clusters")
    p_c.add_argument("--cluster-id", default=None, help="Filter op specifiek Rancher cluster ID")
    p_c.set_defaults(func=cmd_clusters)

    p_w = sub.add_parser("workloads")
    p_w.add_argument("--namespace", required=True)
    p_w.set_defaults(func=cmd_workloads)

    p_p = sub.add_parser("pods")
    p_p.add_argument("--namespace", required=True)
    p_p.set_defaults(func=cmd_pods)

    p_i = sub.add_parser("inspect")
    p_i.add_argument("--namespace", required=True)
    p_i.add_argument("--deployment", required=True)
    p_i.set_defaults(func=cmd_inspect)

    args = parser.parse_args()
    run_cli(args.func, args)


if __name__ == "__main__":
    main()
