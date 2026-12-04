#!/usr/bin/env bash
# Retour arrière des composants applicatifs.
#   scripts/rollback.sh                       -> révision précédente (kubectl rollout undo)
#   scripts/rollback.sh <dockerhub_user> <tag> -> version précise publiée sur Docker Hub
set -euo pipefail

NAMESPACE="${NAMESPACE:-mobility}"
k() { kubectl -n "$NAMESPACE" "$@"; }

if [ $# -eq 2 ]; then
  user="$1"; tag="$2"
  for d in backend etl frontend; do
    k set image deployment/"$d" "$d=docker.io/${user}/urban-mobility-${d}:${tag}"
    k annotate deployment "$d" kubernetes.io/change-cause="rollback vers ${tag}" --overwrite >/dev/null
  done
else
  for d in backend etl frontend; do
    echo "==> Historique $d"; k rollout history deployment/"$d" | tail -n 4
    k rollout undo deployment/"$d"
  done
fi

for d in backend etl frontend; do k rollout status deployment/"$d" --timeout=300s; done
k get deployments -o custom-columns=NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image
