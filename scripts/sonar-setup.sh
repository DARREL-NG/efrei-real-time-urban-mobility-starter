#!/usr/bin/env bash
# Configure SonarQube via l'API Web (idempotent) :
#   - change le mot de passe admin initial ;
#   - crée le projet "urban-mobility" et un token d'analyse ;
#   - crée le Quality Gate "Urban Mobility" (couverture >= 80 %, duplication < 3 %, notes A) et l'associe au projet ;
#   - déclare le webhook Jenkins (nécessaire à waitForQualityGate).
#   Usage : SONAR_ADMIN_PASSWORD=... scripts/sonar-setup.sh [http://localhost:9000]
set -euo pipefail

SONAR="${1:-http://localhost:9000}"
NEW_PASS="${SONAR_ADMIN_PASSWORD:?définir SONAR_ADMIN_PASSWORD}"
JENKINS_WEBHOOK="${JENKINS_WEBHOOK:-http://jenkins:8080/sonarqube-webhook/}"
PROJECT=urban-mobility
GATE="Urban Mobility"

echo "Attente de SonarQube ($SONAR)..."
until curl -fsS "$SONAR/api/system/status" | grep -q '"status":"UP"'; do sleep 5; done

if curl -fsS -u admin:admin "$SONAR/api/authentication/validate" | grep -q '"valid":true'; then
  curl -fsS -u admin:admin -X POST "$SONAR/api/users/change_password" \
    --data-urlencode login=admin --data-urlencode previousPassword=admin --data-urlencode "password=$NEW_PASS"
  echo "Mot de passe admin initial remplacé."
fi
AUTH=(-u "admin:$NEW_PASS")
api() { curl -fsS "${AUTH[@]}" -X POST "$SONAR/api/$1" "${@:2}"; }

curl -fsS "${AUTH[@]}" "$SONAR/api/projects/search?projects=$PROJECT" | grep -q "\"key\":\"$PROJECT\"" \
  || api projects/create --data-urlencode "project=$PROJECT" --data-urlencode "name=Urban Mobility Intelligence" >/dev/null

curl -fsS "${AUTH[@]}" "$SONAR/api/qualitygates/list" | grep -q "\"name\":\"$GATE\"" \
  || api qualitygates/create --data-urlencode "name=$GATE" >/dev/null
# SonarQube 10 ajoute d'office les conditions "Clean as You Code" (nouveau code) à la création :
# une condition déjà présente n'est donc pas une erreur (idempotence).
cond() {
  curl -sS "${AUTH[@]}" -X POST "$SONAR/api/qualitygates/create_condition" --data-urlencode "gateName=$GATE" \
    --data-urlencode "metric=$1" --data-urlencode "op=$2" --data-urlencode "error=$3" \
    | grep -qE '"id"|already exists' || echo "Condition $1 non créée" >&2
}
{
  # Code global (toute la base analysée)
  cond coverage LT 80
  cond duplicated_lines_density GT 3
  cond reliability_rating GT 1
  cond security_rating GT 1
  cond sqale_rating GT 1
  # Nouveau code
  cond new_coverage LT 80
  cond new_duplicated_lines_density GT 3
  cond new_security_hotspots_reviewed LT 100
}
api qualitygates/select --data-urlencode "gateName=$GATE" --data-urlencode "projectKey=$PROJECT" >/dev/null

curl -fsS "${AUTH[@]}" "$SONAR/api/webhooks/list" | grep -q "sonarqube-webhook" \
  || api webhooks/create --data-urlencode name=jenkins --data-urlencode "url=$JENKINS_WEBHOOK" >/dev/null

api user_tokens/revoke --data-urlencode name=jenkins >/dev/null 2>&1 || true
TOKEN=$(api user_tokens/generate --data-urlencode name=jenkins --data-urlencode type=GLOBAL_ANALYSIS_TOKEN \
  | sed -E 's/.*"token":"([^"]+)".*/\1/')
echo "Quality Gate \"$GATE\" associé au projet $PROJECT ; webhook -> $JENKINS_WEBHOOK"
echo "Token d'analyse généré : reportez-le dans jenkins/.env (SONAR_TOKEN=...) puis redémarrez Jenkins."
echo "SONAR_TOKEN=$TOKEN"
