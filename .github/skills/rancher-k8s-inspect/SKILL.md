---
name: rancher-k8s-inspect
description: Inspecteer Rancher clusters en Kubernetes workloads via de lokale Rancher/K8s CLI.
---

# Skill: Rancher & Kubernetes Inspect

## Commando's
- **Cluster & project overzicht**:
  `python3 tools/rancher_k8s_cli.py clusters`
- **Workload overzicht in namespace**:
  `python3 tools/rancher_k8s_cli.py workloads --namespace payments`
- **Pod health & restarts in namespace**:
  `python3 tools/rancher_k8s_cli.py pods --namespace payments`
- **Deployment drift/status check**:
  `python3 tools/rancher_k8s_cli.py inspect --namespace payments --deployment deploy-guard-api`
