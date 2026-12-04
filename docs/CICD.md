# Chaîne CI/CD (Jenkins)

## Étapes du `Jenkinsfile`

| Étape | Action | Blocage |
|---|---|---|
| Checkout | `checkout scm` (fork GitHub, branche `dev`), calcul du tag `IMAGE_TAG = <n° build>-<sha court>` | — |
| Préparation | venv Python + `pip install -r requirements-dev.txt` ‖ `npm ci` (en parallèle) | échec d'installation |
| Tests | `pytest` (JUnit + coverage.xml) ‖ `vitest --coverage` (lcov) | un test en échec |
| Analyse SonarQube | `sonar-scanner` (version = tag, révision = commit) | — |
| Quality Gate | `waitForQualityGate abortPipeline: true` (webhook SonarQube → Jenkins) | Gate ≠ Passed |
| Build Docker | 3 images : `urban-mobility-backend`, `-etl`, `-frontend`, labels OCI version/révision | échec de build |
| Publication | `docker push <user>/urban-mobility-*:<tag>` + `:latest`, affichage des digests | échec de push |
| Déploiement | `scripts/create-secrets.sh` puis `scripts/deploy.sh <user> <tag>` (kubectl apply + rollout status) | rollout non terminé |
| Vérification | `scripts/verify.sh <tag>` : pods Running, images au bon tag, Cassandra 3/3 UN, `/api/health` | contrôle KO |

Déclenchement : `pollSCM('H/2 * * * *')` — un `git push` sur `dev` démarre le pipeline en moins de 2 minutes
(Jenkins local sans URL publique ; avec une URL publique, un webhook GitHub remplace la scrutation).

## Credentials Jenkins (aucune valeur dans le dépôt)

| ID | Type | Usage |
|---|---|---|
| `dockerhub` | Username + password | utilisateur Docker Hub + **token d'accès** (pas le mot de passe du compte) |
| `sonar-token` | Secret text | token d'analyse SonarQube (généré par `scripts/sonar-setup.sh`) |
| `kubeconfig` | Secret file | accès au cluster Kubernetes cible |
| `postgres-password` | Secret text | injecté dans le Secret Kubernetes `mobility-secrets` |
| `grafana-password` | Secret text | idem (compte admin Grafana) |

Ils sont déclarés par **Jenkins Configuration as Code** (`jenkins/casc.yaml`) à partir de variables du
fichier `jenkins/.env` (non versionné) et du fichier monté `jenkins/kubeconfig` (non versionné).
`withCredentials` masque les valeurs dans les logs.

## Mise en place locale

```bash
# 1. Cluster Kubernetes local (crée aussi le réseau Docker "kind" utilisé par Jenkins)
scripts/kind-up.sh
kind get kubeconfig --name mobility --internal > jenkins/kubeconfig

# 2. Variables Jenkins
cp jenkins/.env.example jenkins/.env      # GIT_REPO_URL (fork), DOCKERHUB_USER/TOKEN, mots de passe

# 3. Jenkins + SonarQube
docker compose -f docker-compose.ci.yml --env-file jenkins/.env up -d --build
SONAR_ADMIN_PASSWORD=... scripts/sonar-setup.sh          # projet, Quality Gate, webhook, token
# reporter SONAR_TOKEN dans jenkins/.env puis :
docker compose -f docker-compose.ci.yml --env-file jenkins/.env up -d jenkins
```

Le job `urban-mobility` est créé automatiquement (Job DSL) : http://localhost:8081/job/urban-mobility/

## Images Docker Hub

| Image | Contenu | Base |
|---|---|---|
| `<user>/urban-mobility-backend` | API FastAPI (uvicorn) | python:3.11-slim, multi-étapes, UID 10001 |
| `<user>/urban-mobility-etl` | pipeline ETL + métriques :8001 | python:3.11-slim, multi-étapes, UID 10001 |
| `<user>/urban-mobility-frontend` | build Vite servi par nginx, proxy `/api` | nginx-unprivileged:1.27-alpine |

Tags : `<n° build>-<sha court>` (immuable, traçable vers le commit et le build Jenkins) et `latest`.
Labels OCI `org.opencontainers.image.version` / `.revision` lisibles par `docker inspect`.

Vérification sur un environnement distinct : `docker pull <user>/urban-mobility-backend:<tag>` puis
`docker run` (c'est ce que fait le cluster Kubernetes, qui tire les images depuis Docker Hub).
