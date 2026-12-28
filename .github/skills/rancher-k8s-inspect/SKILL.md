---
name: rancher-k8s-inspect
description: Inspect Rancher clusters and Kubernetes workloads/pods via the local Rancher/K8s CLI.
---

# Skill: Rancher & Kubernetes Inspect

## Commands
- **Cluster & project overview**:
  `python3 tools/rancher_k8s_cli.py clusters`
- **Workload overview in namespace**:
  `python3 tools/rancher_k8s_cli.py workloads --namespace payments`
- **Pod health & restarts in namespace**:
  `python3 tools/rancher_k8s_cli.py pods --namespace payments`
- **Deployment drift/status check**:
  `python3 tools/rancher_k8s_cli.py inspect --namespace payments --deployment deploy-guard-api`
