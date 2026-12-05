#!/usr/bin/env bash
# Vérification post-déploiement : pods, services, volumes, endpoints, santé applicative, topologie Cassandra.
#   Usage : scripts/verify.sh [image_tag_attendu]
set -euo pipefail

NAMESPACE="${NAMESPACE:-mobility}"
EXPECTED_TAG="${1:-}"
k() { kubectl -n "$NAMESPACE" "$@"; }

echo "==> Pods";        k get pods -o wide
echo "==> Services";    k get svc
echo "==> Volumes";     k get pvc
echo "==> Endpoints";   k get endpoints backend frontend cassandra postgres

fail=0
# Après un rolling update, les anciens pods peuvent encore être en cours d'arrêt : on attend leur disparition
for _ in $(seq 1 24); do
  k get pods --no-headers | grep -q Terminating || break
  sleep 5
done
not_ready=$(k get pods --no-headers | awk '$3 != "Running" && $3 != "Completed" {print $1}' || true)
if [ -n "$not_ready" ]; then echo "ERREUR : pods non Running : $not_ready"; fail=1; fi

if [ -n "$EXPECTED_TAG" ]; then
  for d in backend etl frontend; do
    image=$(k get deployment "$d" -o jsonpath='{.spec.template.spec.containers[0].image}')
    case "$image" in *":$EXPECTED_TAG") echo "OK  $d -> $image" ;; *) echo "ERREUR : $d utilise $image"; fail=1 ;; esac
  done
fi

ready=$(k get statefulset cassandra -o jsonpath='{.status.readyReplicas}')
echo "==> Cassandra : ${ready:-0}/3 réplicas prêts"
[ "${ready:-0}" = "3" ] || { echo "ERREUR : cluster Cassandra incomplet"; fail=1; }
k exec cassandra-0 -c cassandra -- nodetool status || fail=1

echo "==> Santé de l'API (depuis le cluster, via le Service frontend -> proxy nginx -> backend)"
health=$(k run "verify-$RANDOM" --rm -i --restart=Never --quiet --image=curlimages/curl:8.11.1 -- \
  curl -fsS --max-time 10 http://frontend/api/health || true)
echo "$health"
echo "$health" | grep -q '"postgres":"ok"' || { echo "ERREUR : /api/health KO"; fail=1; }

[ "$fail" -eq 0 ] && echo "==> Vérification OK" || { echo "==> Vérification ÉCHOUÉE"; exit 1; }
