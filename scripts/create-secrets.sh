#!/usr/bin/env bash
# Crée/met à jour le Secret Kubernetes "mobility-secrets" SANS l'écrire sur disque ni dans Git.
# Valeurs lues dans l'environnement (Jenkins : credentials injectés ; local : variables exportées).
# Si une valeur est absente et que le Secret existe déjà, la valeur existante est conservée ;
# sinon un mot de passe aléatoire est généré.
set -euo pipefail

NAMESPACE="${NAMESPACE:-mobility}"
kubectl get namespace "$NAMESPACE" >/dev/null 2>&1 || kubectl create namespace "$NAMESPACE"

existing() {
  kubectl -n "$NAMESPACE" get secret mobility-secrets -o "jsonpath={.data.$1}" 2>/dev/null | base64 -d 2>/dev/null || true
}
random() { head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24; }

PG_USER="${POSTGRES_USER:-mobility}"
PG_PASSWORD="${POSTGRES_PASSWORD:-$(existing POSTGRES_PASSWORD)}"
GF_PASSWORD="${GRAFANA_ADMIN_PASSWORD:-$(existing GRAFANA_ADMIN_PASSWORD)}"
[ -n "$PG_PASSWORD" ] || PG_PASSWORD="$(random)"
[ -n "$GF_PASSWORD" ] || GF_PASSWORD="$(random)"

kubectl -n "$NAMESPACE" create secret generic mobility-secrets \
  --from-literal=POSTGRES_USER="$PG_USER" \
  --from-literal=POSTGRES_PASSWORD="$PG_PASSWORD" \
  --from-literal=GRAFANA_ADMIN_PASSWORD="$GF_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f - >/dev/null

echo "Secret mobility-secrets à jour dans le namespace $NAMESPACE (valeurs non affichées)."
