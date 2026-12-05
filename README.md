# Real-Time Urban Mobility Intelligence

**EFREI — Master 2 DE2 — Intégration continue et déploiement continu — projet individuel**

Plateforme de supervision de la flotte de vélos électriques **Dott à Paris** : collecte périodique
(GBFS + Open-Meteo), ETL Pandas, stockage **PostgreSQL** (état courant) et **Cassandra** (historique,
RF = 3 sur 3 nœuds), API **FastAPI**, dashboard **React**, chaîne **Jenkins → SonarQube → Docker Hub →
Kubernetes**, supervision **Prometheus / Grafana**.

```text
 Dott GBFS ─┐                     ┌─► PostgreSQL (état courant, agrégats, journal) ─┐
            ├─► ETL Python/Pandas ┤                                                 ├─► API FastAPI ─► Dashboard React
 Open-Meteo ┘   (toutes les 5 min)└─► Cassandra x3, RF=3 (historique des snapshots) ┘       │              (nginx)
                     │                                                                     │
                     └──────────────── métriques ─────► Prometheus ◄───────────────────────┘ ──► Grafana
```

## Sommaire de la documentation

| Document | Contenu |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Architecture, choix technologiques, organisation du dépôt |
| [docs/DATA.md](docs/DATA.md) | Sources, transformations ETL, règles métier, modèles PostgreSQL / Cassandra |
| [docs/API.md](docs/API.md) | Endpoints FastAPI et filtres |
| [docs/TESTS.md](docs/TESTS.md) | Tests, couverture, périmètre exclu, SonarQube et Quality Gate |
| [docs/CICD.md](docs/CICD.md) | Pipeline Jenkins, credentials, images Docker Hub |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Kubernetes, déploiement, vérification, mise à jour et rollback |
| [docs/CASSANDRA.md](docs/CASSANDRA.md) | Réplication RF=3, niveaux de cohérence, protocole des tests de panne |
| [docs/cassandra/results.md](docs/cassandra/results.md) | Résultats des scénarios ONE / QUORUM / ALL |
| [docs/MONITORING.md](docs/MONITORING.md) | Prometheus, Grafana, lecture des indicateurs |
| [docs/DEMO.md](docs/DEMO.md) | Déroulé de la vidéo, captures à joindre, résultats vérifiés |

## Démarrage rapide (local, Docker Compose)

Prérequis : Docker, Git. (Python 3.11 et Node 20 pour développer hors conteneurs.)

```bash
git clone https://github.com/<VOTRE_UTILISATEUR>/efrei-real-time-urban-mobility-starter.git
cd efrei-real-time-urban-mobility-starter && git checkout dev
cp .env.example .env            # renseigner POSTGRES_PASSWORD et GRAFANA_ADMIN_PASSWORD
docker compose up -d --build
```

| Service | URL |
|---|---|
| Dashboard métier | http://localhost:8080 |
| API (Swagger) | http://localhost:8000/docs |
| Prometheus | http://localhost:9090 |
| Grafana (admin / `GRAFANA_ADMIN_PASSWORD`) | http://localhost:3000 |

Le premier snapshot est chargé dès que Cassandra est prête (~1 à 2 min), puis toutes les 5 minutes.

## Développement sans conteneurs

```bash
python -m venv .venv && . .venv/bin/activate     # Windows : .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest                                  # tests + couverture (coverage.xml)
python -m data_pipeline --once                    # un snapshot (PostgreSQL/Cassandra du compose)
uvicorn backend.app.main:app --reload             # API sur :8000
cd frontend && npm ci && npm run dev              # dashboard sur :5173 (proxy /api -> :8000)
```

## Chaîne CI/CD et déploiement Kubernetes

```bash
scripts/kind-up.sh                                # cluster local 1 control-plane + 3 workers
docker compose -f docker-compose.ci.yml --env-file jenkins/.env up -d --build   # Jenkins + SonarQube
```

Détails : [docs/CICD.md](docs/CICD.md) et [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Sécurité

Aucun secret n'est versionné : `.env`, `jenkins/.env` et `jenkins/kubeconfig` sont ignorés par Git ;
les mots de passe sont injectés par Jenkins (credentials) dans un Secret Kubernetes créé à la volée
(`scripts/create-secrets.sh`). Les images s'exécutent avec un utilisateur non-root.

## Sources et attributions

- Données véhicules : [Dott GBFS](https://gbfs.api.ridedott.com/public/v2/paris/gbfs.json) (standard [GBFS](https://gbfs.org/))
- Météo : [Open-Meteo](https://open-meteo.com/) (CC BY 4.0)
- Fond de carte : © OpenStreetMap contributors
- Starter kit : [Santoudllo/efrei-real-time-urban-mobility-starter](https://github.com/Santoudllo/efrei-real-time-urban-mobility-starter) (clients `starter/api` réutilisés par l'ETL)
