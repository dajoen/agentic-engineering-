#!/usr/bin/env python3
"""Lokale Rancher & Kubernetes inspectie CLI (zonder MCP)."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import emit_json, http_json, is_demo_mode, load_demo_json, record_evidence


def cmd_clusters(_args):
    if is_demo_mode():
        db = load_demo_json("rancher_clusters.json")
        result = {"clusters": db["clusters"]}
    else:
        base = os.environ["RANCHER_BASE_URL"].rstrip("/")
        raw = http_json(f"{base}/v3/clusters", os.environ["RANCHER_API_TOKEN"])
        result = {
            "clusters": [
                {
                    "id": c["id"],
                    "name": c["name"],
                    "state": c["state"],
                    "k8s_version": c.get("version", {}).get("gitVersion"),
                }
                for c in raw.get("data", [])
            ]
        }
    record_evidence(
        "rancher_cluster_inspected",
        "PASS",
        "rancher_k8s_cli",
        f"{len(result['clusters'])} cluster(s) geïnspecteerd",
    )
    emit_json(result)


def cmd_workloads(args):
    if is_demo_mode():
        db = load_demo_json("rancher_clusters.json")
        workloads = [w for w in db["workloads"] if w["namespace"] == args.namespace]
        result = {"namespace": args.namespace, "workloads": workloads}
        status = "PASS"
    else:
        proc = subprocess.run(
            ["kubectl", "get", "deployments", "-n", args.namespace, "-o", "json"],
            capture_output=True, text=True, check=False,
        )
        status = "PASS" if proc.returncode == 0 else "FAIL"
        result = {
            "namespace": args.namespace,
            "returncode": proc.returncode,
            "stdout": proc.stdout[:1500],
            "stderr": proc.stderr[:500] if proc.stderr else "",
        }
    record_evidence(
        "rancher_cluster_inspected",
        status,
        "rancher_k8s_cli",
        f"Workloads in namespace '{args.namespace}' gecontroleerd",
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
        proc = subprocess.run(
            ["kubectl", "get", "deployment", args.deployment, "-n", args.namespace, "-o", "json"],
            capture_output=True, text=True, check=False,
        )
        status = "PASS" if proc.returncode == 0 else "FAIL"
        result = {
            "namespace": args.namespace,
            "deployment": args.deployment,
            "returncode": proc.returncode,
            "stdout": proc.stdout[:1500],
            "stderr": proc.stderr[:500] if proc.stderr else "",
        }
    record_evidence(
        "rancher_cluster_inspected",
        status,
        "rancher_k8s_cli",
        f"Deployment {args.deployment} geïnspecteerd",
        details={"namespace": args.namespace, "deployment": args.deployment},
    )
    emit_json(result)
    sys.exit(0 if status == "PASS" else 1)


def main():
    parser = argparse.ArgumentParser(description="Lokale Rancher & Kubernetes CLI (No-MCP)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_c = sub.add_parser("clusters")
    p_c.set_defaults(func=cmd_clusters)

    p_w = sub.add_parser("workloads")
    p_w.add_argument("--namespace", required=True)
    p_w.set_defaults(func=cmd_workloads)

    p_i = sub.add_parser("inspect")
    p_i.add_argument("--namespace", required=True)
    p_i.add_argument("--deployment", required=True)
    p_i.set_defaults(func=cmd_inspect)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
