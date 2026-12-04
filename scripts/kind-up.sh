#!/usr/bin/env bash
# Crée le cluster Kubernetes local "mobility" (kind : 1 control-plane + 3 workers).
# Prérequis : Docker (≥ 10 Go de RAM alloués pour Cassandra x3 + supervision), kind, kubectl.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME=mobility

if kind get clusters 2>/dev/null | grep -qx "$NAME"; then
  echo "Cluster $NAME déjà présent."
else
  kind create cluster --config "$ROOT/k8s/kind-config.yaml" --wait 120s
fi
kubectl cluster-info --context "kind-$NAME"
kubectl get nodes -o wide
echo
echo "Kubeconfig pour Jenkins (réseau Docker 'kind') :"
echo "  kind get kubeconfig --name $NAME --internal > jenkins/kubeconfig"
