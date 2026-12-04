#!/usr/bin/env bash
# Déploie la version validée sur Kubernetes.
#   Usage : scripts/deploy.sh <dockerhub_user> <image_tag>
# Étapes : ConfigMaps de supervision -> manifests (kustomize) avec images taguées -> attente des rollouts.
set -euo pipefail

DOCKERHUB_USER="${1:?usage: deploy.sh <dockerhub_user> <image_tag>}"
IMAGE_TAG="${2:?usage: deploy.sh <dockerhub_user> <image_tag>}"
NAMESPACE="${NAMESPACE:-mobility}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TIMEOUT="${ROLLOUT_TIMEOUT:-600s}"

echo "==> Déploiement de ${DOCKERHUB_USER}/urban-mobility-*:${IMAGE_TAG} dans le namespace ${NAMESPACE}"
kubectl get namespace "$NAMESPACE" >/dev/null 2>&1 || kubectl create namespace "$NAMESPACE"

# Configuration de supervision générée depuis monitoring/ (source unique partagée avec docker compose)
apply_cm() { kubectl -n "$NAMESPACE" create configmap "$1" "${@:2}" --dry-run=client -o yaml | kubectl apply -f -; }
apply_cm prometheus-rules --from-file=alerts.yml="$ROOT/monitoring/prometheus/alerts.yml"
apply_cm grafana-datasources --from-file="$ROOT/monitoring/grafana/provisioning/datasources/"
apply_cm grafana-dashboard-providers --from-file="$ROOT/monitoring/grafana/provisioning/dashboards/"
apply_cm grafana-dashboards --from-file="$ROOT/monitoring/grafana/dashboards/"

# Manifests : remplacement des images logiques par les images Docker Hub taguées (commit)
kubectl kustomize "$ROOT/k8s" \
  | sed -E "s#docker.io/DOCKERHUB_USER/(urban-mobility-[a-z]+):latest#docker.io/${DOCKERHUB_USER}/\1:${IMAGE_TAG}#g" \
  | kubectl apply -f -

# Trace de la version déployée (utile pour le rollback)
for d in backend etl frontend; do
  kubectl -n "$NAMESPACE" annotate deployment "$d" kubernetes.io/change-cause="image ${IMAGE_TAG}" --overwrite >/dev/null
done

echo "==> Attente des rollouts"
kubectl -n "$NAMESPACE" rollout status statefulset/postgres --timeout="$TIMEOUT"
kubectl -n "$NAMESPACE" rollout status statefulset/cassandra --timeout="${CASSANDRA_TIMEOUT:-900s}"
for d in backend etl frontend prometheus grafana kube-state-metrics; do
  kubectl -n "$NAMESPACE" rollout status deployment/"$d" --timeout="$TIMEOUT"
done
echo "==> Déploiement terminé : ${IMAGE_TAG}"
