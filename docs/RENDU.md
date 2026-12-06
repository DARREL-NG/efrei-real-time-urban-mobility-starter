# Rendu — Urban Mobility Intelligence (CI/CD M2 DE2 EFREI)

**Auteur :** Darrel Ngadjui · **Branche :** `dev`

| # | Élément demandé | Où le trouver |
|---|---|---|
| 1 | Dépôt GitHub personnel | https://github.com/DARREL-NG/efrei-real-time-urban-mobility-starter/tree/dev |
| 2 | Fichiers sources et configurations | Dépôt (archive `02-Sources.zip` jointe) : `data_pipeline/` (ETL), `backend/` (API FastAPI), `frontend/` (React), `database/` (schémas PostgreSQL et Cassandra), `k8s/` (manifests), `monitoring/` (Prometheus, Grafana), `jenkins/` + `Jenkinsfile` (CI/CD), `sonar-project.properties`, `docker-compose*.yml`, `scripts/` |
| 3 | Preuves Jenkins et SonarQube | `docs/screenshots/04-jenkins-stage-view.png` (builds #2 et #3 réussis, #3 déployé sur le VPS), `05-jenkins-build-*-console-verification.png`, `06-sonarqube-projet.png` (Quality Gate **Passed**, couverture 96,4 %, duplication 0 %), `07-sonarqube-quality-gate.png` |
| 4 | Images Docker Hub | https://hub.docker.com/r/darrelng/urban-mobility-etl · https://hub.docker.com/r/darrelng/urban-mobility-backend · https://hub.docker.com/r/darrelng/urban-mobility-frontend — tags `<build>-<sha>` (ex. `3-54ff900`) + `latest` ; captures `08-` et `09-dockerhub-*.png` |
| 5 | Vérification du déploiement Kubernetes | Application en ligne : **http://209.38.104.1:30080** (VPS DigitalOcean, K3s) · Grafana : http://209.38.104.1:30030 · Prometheus : http://209.38.104.1:30090 · `docs/screenshots/15-kubectl-vps.png/.txt` (nœud, deployments, StatefulSets, pods, services, PVC) · stage « Vérification » du pipeline (`scripts/verify.sh`) · `docs/DEPLOYMENT.md` |
| 6 | Tests de réplication et de cohérence Cassandra | `docs/cassandra/results.md` (5 scénarios, 25 opérations, toutes conformes ; lecture obsolète observée en ONE) · analyse : `docs/CASSANDRA.md` · script : `cassandra/scenarios.sh` |
| 7 | Documentation technique | `README.md` + `docs/` : ARCHITECTURE, DATA, API, TESTS, CICD, DEPLOYMENT, CASSANDRA, MONITORING, DEMO |
| 8 | Vidéo de présentation (10 min) | Fichier `08-Video-presentation.mp4` joint au rendu |

## Résultats clés

- **Données réelles** : ~5 100 véhicules Dott (GBFS) + météo Open-Meteo, collectés toutes les 5 min.
- **Tests** : 116 tests Python (couverture 96 %) + 23 tests frontend.
- **SonarQube** : Quality Gate Passed — couverture 96,4 %, duplication 0 %, 0 bug, 0 vulnérabilité, notes A.
- **Pipeline Jenkins** : Checkout → Préparation → Tests → SonarQube → Quality Gate → Build Docker → Docker Hub → Déploiement Kubernetes → Vérification.
- **Kubernetes** : Cassandra StatefulSet 3 réplicas (RF = 3), PostgreSQL, ETL, API et dashboard (2 réplicas, rolling update sans interruption), Prometheus, Grafana, kube-state-metrics.
- **Sécurité** : aucun mot de passe, token ni kubeconfig dans le dépôt (Secrets Kubernetes et credentials Jenkins créés hors Git).
