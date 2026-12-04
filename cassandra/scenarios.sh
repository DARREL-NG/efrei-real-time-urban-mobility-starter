#!/usr/bin/env bash
# Scénarios de réplication / cohérence Cassandra (RF = 3, 3 nœuds) — cahier des charges §5.8.
# Chaque opération est consignée (commande, niveau de cohérence, état des nœuds, résultat)
# dans docs/cassandra/results.md.
#
#   Usage : cassandra/scenarios.sh [all|setup|s1|s2|s3|s4|s5]
#
# Les pannes sont simulées en réduisant le StatefulSet (le pod disparaît, l'anneau le voit "DN"),
# puis en le remettant à 3 réplicas. À n'exécuter que sur l'environnement de test.
set -uo pipefail

NS="${NAMESPACE:-mobility}"
KS="${CASSANDRA_KEYSPACE:-mobility}"
TABLE="$KS.consistency_test"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${RESULTS_FILE:-$ROOT/docs/cassandra/results.md}"
mkdir -p "$(dirname "$OUT")"

k() { kubectl -n "$NS" "$@"; }
log() { printf '%s\n' "$*" | tee -a "$OUT"; }
block() { printf '```text\n%s\n```\n\n' "$1" >> "$OUT"; printf '%s\n' "$1"; }

ring() {
  # État des nœuds vu depuis cassandra-0 (UN = Up/Normal, DN = Down/Normal)
  k exec cassandra-0 -c cassandra -- nodetool status "$KS" 2>&1 | grep -E '^(UN|DN|UJ|UL|DL|DJ)' \
    | awk '{printf "%s %s | ", $1, $2}'
}

# cql <pod> <CONSISTENCY> <requête> <attendu: ok|fail> <description>
cql() {
  local pod="$1" cl="$2" stmt="$3" expected="$4" desc="$5" output rc verdict
  output=$(k exec "$pod" -c cassandra -- cqlsh --request-timeout=15 -e "CONSISTENCY $cl; $stmt" 2>&1)
  rc=$?
  if [ $rc -eq 0 ] && ! grep -qE 'Unavailable|Timeout|NoHostAvailable|Error' <<<"$output"; then
    status="SUCCÈS"
  else
    status="ÉCHEC"
  fi
  if { [ "$expected" = ok ] && [ "$status" = SUCCÈS ]; } || { [ "$expected" = fail ] && [ "$status" = ÉCHEC ]; }; then
    verdict="conforme"
  else
    verdict="NON CONFORME"
  fi
  local summary
  summary=$(grep -vE '^(Consistency level set|$)' <<<"$output" | sed 's/^/    /' | tail -n 8)
  log "| \`$cl\` | $desc | $status | $verdict |"
  printf '<details><summary>%s — %s via %s</summary>\n\n```text\n$ kubectl exec %s -- cqlsh -e "CONSISTENCY %s; %s"\n%s\n```\n</details>\n\n' \
    "$desc" "$cl" "$pod" "$pod" "$cl" "$stmt" "$summary" >> "$OUT.details"
}

table_header() {
  log ""
  log "**État des nœuds :** $(ring)"
  log ""
  log "| Niveau | Opération | Résultat | Attendu |"
  log "|---|---|---|---|"
}

flush_details() {
  if [ -f "$OUT.details" ]; then
    { echo; echo "Détail des commandes :"; echo; cat "$OUT.details"; } >> "$OUT"
    rm -f "$OUT.details"
  fi
}

scale() {
  local n="$1"
  log ""
  log "> \`kubectl -n $NS scale statefulset/cassandra --replicas=$n\`"
  k scale statefulset/cassandra --replicas="$n" >/dev/null
  if [ "$n" -lt 3 ]; then
    for i in $(seq "$n" 2); do k wait --for=delete pod/cassandra-"$i" --timeout=300s >/dev/null 2>&1 || true; done
    # Laisse le temps au gossip de marquer les nœuds DOWN
    for _ in $(seq 1 30); do
      [ "$(ring | grep -o 'DN' | wc -l)" -ge $((3 - n)) ] && break; sleep 5
    done
  else
    k rollout status statefulset/cassandra --timeout=900s >/dev/null
    for _ in $(seq 1 60); do
      [ "$(ring | grep -o 'UN' | wc -l)" -ge 3 ] && break; sleep 5
    done
  fi
}

setup() {
  : > "$OUT"
  log "# Résultats des tests de réplication et de cohérence Cassandra"
  log ""
  log "- Date d'exécution : $(date -u '+%Y-%m-%d %H:%M UTC')"
  log "- Cluster : StatefulSet \`cassandra\` (3 réplicas), namespace \`$NS\`"
  log "- Keyspace : \`$KS\`, table de test : \`$TABLE\`"
  log ""
  log "## Préparation et topologie"
  k exec cassandra-0 -c cassandra -- cqlsh -e "
    CREATE KEYSPACE IF NOT EXISTS $KS WITH replication = {'class': 'NetworkTopologyStrategy', 'datacenter1': 3};
    CREATE TABLE IF NOT EXISTS $TABLE (id text PRIMARY KEY, value text, written_by text);" >/dev/null
  log ""
  log "\`DESCRIBE KEYSPACE\` :"
  block "$(k exec cassandra-0 -c cassandra -- cqlsh -e "DESCRIBE KEYSPACE $KS" 2>&1 | grep -E 'CREATE KEYSPACE')"
  log "\`nodetool status $KS\` (Owns effective = part des données détenue par chaque nœud ; 100 % chacun avec RF=3 sur 3 nœuds) :"
  block "$(k exec cassandra-0 -c cassandra -- nodetool status "$KS" 2>&1)"
  log "\`nodetool getendpoints $KS consistency_test s1-one\` (réplicas d'une clé) :"
  block "$(k exec cassandra-0 -c cassandra -- nodetool getendpoints "$KS" consistency_test s1-one 2>&1)"
}

s1() {
  log "## Scénario 1 — cluster sain (3/3 nœuds UP)"
  table_header
  for cl in ONE QUORUM ALL; do
    key="s1-$(tr '[:upper:]' '[:lower:]' <<<"$cl")"
    cql cassandra-0 "$cl" "INSERT INTO $TABLE (id, value, written_by) VALUES ('$key', 'v1', 'S1 $cl');" ok "écriture $key"
    cql cassandra-0 "$cl" "SELECT * FROM $TABLE WHERE id = '$key';" ok "lecture $key"
  done
  flush_details
  log ""
  log "**Interprétation :** avec 3 réplicas disponibles, ONE (1 réponse), QUORUM (2) et ALL (3) sont tous satisfaits ; la valeur lue est identique quel que soit le niveau."
  log ""
}

s2() {
  log "## Scénario 2 — un nœud indisponible (cassandra-2 arrêté)"
  scale 2
  table_header
  cql cassandra-0 ONE "INSERT INTO $TABLE (id, value, written_by) VALUES ('s2-one', 'v1', 'S2 ONE');" ok "écriture s2-one"
  cql cassandra-0 ONE "SELECT * FROM $TABLE WHERE id = 's2-one';" ok "lecture s2-one"
  cql cassandra-0 QUORUM "INSERT INTO $TABLE (id, value, written_by) VALUES ('s2-quorum', 'v1', 'S2 QUORUM');" ok "écriture s2-quorum"
  cql cassandra-0 QUORUM "SELECT * FROM $TABLE WHERE id = 's2-quorum';" ok "lecture s2-quorum"
  cql cassandra-0 ALL "INSERT INTO $TABLE (id, value, written_by) VALUES ('s2-all', 'v1', 'S2 ALL');" fail "écriture s2-all"
  cql cassandra-0 ALL "SELECT * FROM $TABLE WHERE id = 's1-all';" fail "lecture s1-all"
  flush_details
  log ""
  log "**Interprétation :** 2 réplicas sur 3 répondent. ONE (1) et QUORUM (2 = ⌊3/2⌋+1) réussissent ; ALL exige les 3 réplicas et échoue (\`Unavailable\`). Les écritures manquées par cassandra-2 sont conservées en *hints* par le coordinateur."
  log ""
}

s3() {
  log "## Scénario 3 — retour du nœud et convergence"
  log ""
  log "Hints en attente avant le retour : "
  block "$(k exec cassandra-0 -c cassandra -- nodetool listpendinghints 2>&1)"
  scale 3
  sleep 20
  log "Réintégration : \`nodetool status\`"
  block "$(k exec cassandra-0 -c cassandra -- nodetool status "$KS" 2>&1)"
  log "Réparation anti-entropie : \`nodetool repair -full $KS consistency_test\` sur cassandra-2"
  block "$(k exec cassandra-2 -c cassandra -- nodetool repair -full "$KS" consistency_test 2>&1 | tail -n 3)"
  table_header
  cql cassandra-2 ALL "SELECT * FROM $TABLE WHERE id IN ('s2-one', 's2-quorum');" ok "lecture ALL des clés écrites pendant la panne"
  cql cassandra-2 ALL "INSERT INTO $TABLE (id, value, written_by) VALUES ('s3-all', 'v1', 'S3 ALL');" ok "écriture s3-all"
  flush_details
  log ""
  log "**Interprétation :** le nœud a rejoint l'anneau (UN). Les *hints* rejoués et la réparation complètent les données manquées : une lecture ALL (3 réplicas) renvoie les clés écrites pendant la panne. ALL fonctionne de nouveau."
  log ""
}

s4() {
  log "## Scénario 4 — deux nœuds indisponibles (un seul réplica accessible)"
  scale 1
  table_header
  cql cassandra-0 ONE "INSERT INTO $TABLE (id, value, written_by) VALUES ('s4-one', 'v1', 'S4 ONE');" ok "écriture s4-one"
  cql cassandra-0 ONE "SELECT * FROM $TABLE WHERE id = 's1-quorum';" ok "lecture s1-quorum"
  cql cassandra-0 QUORUM "INSERT INTO $TABLE (id, value, written_by) VALUES ('s4-quorum', 'v1', 'S4 QUORUM');" fail "écriture s4-quorum"
  cql cassandra-0 QUORUM "SELECT * FROM $TABLE WHERE id = 's1-quorum';" fail "lecture s1-quorum"
  cql cassandra-0 ALL "SELECT * FROM $TABLE WHERE id = 's1-all';" fail "lecture s1-all"
  flush_details
  log ""
  log "**Interprétation :** un seul réplica vivant : seul ONE fonctionne. QUORUM (2) et ALL (3) échouent. C'est la limite de disponibilité : l'application (écritures LOCAL_QUORUM) refuse alors d'écrire plutôt que de risquer l'incohérence ; l'ETL marque le snapshot *partial* et PostgreSQL continue de servir l'état courant."
  scale 3
  log ""
}

s5() {
  log "## Scénario 5 — cohérence des lectures selon le niveau d'écriture"
  log ""
  log "Protocole : la clé \`s5\` vaut \`v1\` (écrite en ALL). cassandra-2 est arrêté, les hints sont désactivés pour que le nœud ne rattrape pas la mise à jour, puis \`v2\` est écrite en ONE. Au retour de cassandra-2, on lit \`s5\` en ONE puis en QUORUM depuis cassandra-2."
  k exec cassandra-0 -c cassandra -- cqlsh -e "CONSISTENCY ALL; INSERT INTO $TABLE (id, value, written_by) VALUES ('s5', 'v1', 'S5 ALL');" >/dev/null
  for p in cassandra-0 cassandra-1; do k exec "$p" -c cassandra -- nodetool disablehandoff; done
  scale 2
  table_header
  cql cassandra-0 ONE "UPDATE $TABLE SET value = 'v2', written_by = 'S5 ONE' WHERE id = 's5';" ok "écriture v2 en ONE (2 réplicas reçoivent v2)"
  scale 3
  for p in cassandra-0 cassandra-1; do k exec "$p" -c cassandra -- nodetool enablehandoff; done
  table_header
  for i in 1 2 3; do
    cql cassandra-2 ONE "SELECT value, writetime(value) FROM $TABLE WHERE id = 's5';" ok "lecture ONE n°$i (peut renvoyer v1 obsolète)"
  done
  cql cassandra-2 QUORUM "SELECT value, writetime(value) FROM $TABLE WHERE id = 's5';" ok "lecture QUORUM (renvoie v2, déclenche read repair)"
  cql cassandra-2 ALL "SELECT value, writetime(value) FROM $TABLE WHERE id = 's5';" ok "lecture ALL après read repair"
  flush_details
  log ""
  log "**Interprétation :** une écriture en ONE suivie d'une lecture en ONE ne garantit pas de lire la dernière valeur (R + W = 2 ≤ RF = 3) : si la lecture est servie par le réplica en retard, elle renvoie \`v1\`. En QUORUM, R + W > RF : au moins un réplica interrogé possède \`v2\` et la valeur au *writetime* le plus récent l'emporte ; le coordinateur répare ensuite le réplica obsolète (*read repair*). Les niveaux de cohérence ne remplacent pas une gestion applicative des conflits (*last-write-wins* par horodatage)."
  log ""
}

case "${1:-all}" in
  setup) setup ;;
  s1) s1 ;; s2) s2 ;; s3) s3 ;; s4) s4 ;; s5) s5 ;;
  all) setup; s1; s2; s3; s4; s5; log "_Fin des scénarios — $(date -u '+%H:%M UTC')_" ;;
  *) echo "usage: $0 [all|setup|s1|s2|s3|s4|s5]"; exit 2 ;;
esac
