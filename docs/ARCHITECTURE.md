# Architecture et choix techniques

## Vue d'ensemble

| Domaine | Technologie | Rôle |
|---|---|---|
| Collecte & ETL | Python 3.11, Pandas, requests | Collecte Dott GBFS + Open-Meteo toutes les 5 min, nettoyage, normalisation, chargement |
| Stockage courant | PostgreSQL 16 | État courant de la flotte, référentiel des types, agrégats par snapshot, journal d'ingestion |
| Historique | Cassandra 4.1 (3 nœuds, RF=3) | Snapshots par véhicule et agrégats journaliers, TTL 30 jours |
| Backend | FastAPI, psycopg 3 (pool), cassandra-driver | API REST documentée (OpenAPI), filtres, health check, métriques |
| Dashboard | React 18, Vite, Recharts, React Leaflet | KPI, graphiques, carte, filtres, rafraîchissement |
| Conteneurs | Docker multi-étapes, nginx-unprivileged | Images non-root, tag = `<build>-<commit>` |
| CI/CD | Jenkins (configuration as code), SonarQube | Tests, analyse, Quality Gate, build, publication, déploiement |
| Orchestration | Kubernetes (kind en local, K3s sur VPS) | Deployments, StatefulSets, Services, PVC, ConfigMap/Secret |
| Supervision | Prometheus, kube-state-metrics, cAdvisor, Grafana | Santé des services, ressources, Cassandra, pipeline |

## Flux de données

1. **Extraction** (`data_pipeline/extract.py`) : découverte GBFS → `free_bike_status` (+ `vehicle_types`),
   météo Open-Meteo. Ré-essais avec backoff exponentiel (1 s, 2 s, 4 s). Si la météo échoue, le snapshot
   est quand même chargé (statut `partial`).
2. **Transformation** (`data_pipeline/transform.py`) : validation et normalisation (cf. [DATA.md](DATA.md)),
   rapport qualité (rejets par motif).
3. **Chargement PostgreSQL** (`storage/postgres.py`) dans **une transaction** : upsert des véhicules,
   suppression des véhicules absents du flux, agrégat du snapshot. Le dashboard ne voit jamais un état partiel.
4. **Historisation Cassandra** (`storage/cassandra.py`) : écritures concurrentes préparées en `LOCAL_QUORUM`.
   Best effort : si Cassandra est indisponible, l'état courant reste servi et l'exécution est marquée `partial`.
5. **Journal** `ingestion_runs` : statut, volumes, durée, erreurs → date de dernière ingestion du dashboard.

### Pourquoi deux bases ?

- **PostgreSQL** répond aux requêtes du dashboard : filtres combinés (batterie, autonomie, statut, type),
  agrégats, jointure avec le référentiel. Volume borné (~5 000 lignes courantes, 288 agrégats/jour).
- **Cassandra** absorbe l'historique en écriture intensive (~5 000 lignes toutes les 5 min, 1,4 M/jour),
  modélisé par requête (`bike_id` → snapshots triés par date), répliqué sur 3 nœuds et tolérant aux pannes.
- Il n'y a **pas de réplication native** entre les deux : c'est le pipeline qui alimente explicitement chacune.

## Organisation du dépôt

```text
starter/            clients API du starter kit (réutilisés par l'ETL)
data_pipeline/      ETL : config, extract, transform, pipeline, storage/{postgres,cassandra}, métriques, Dockerfile
backend/            API FastAPI (app/main.py, filters, analytics, repository, schemas, metrics), Dockerfile
frontend/           Dashboard React (src/lib = logique testée, src/components = UI), Dockerfile + nginx
database/           Schémas PostgreSQL (schema.sql) et Cassandra (schema.cql), appliqués par l'ETL
tests/              Tests pytest (etl/, api/) + tests du starter
k8s/                Manifests Kubernetes (base/, monitoring/), kustomization, config kind
cassandra/          Script des scénarios de réplication/cohérence
monitoring/         Configuration Prometheus (règles d'alerte) et Grafana (datasource, dashboard)
jenkins/            Image Jenkins + plugins + configuration as code
scripts/            Secrets, déploiement, vérification, rollback, setup SonarQube, cluster kind
docs/               Documentation
Jenkinsfile         Pipeline CI/CD
docker-compose.yml  Stack applicative locale ; docker-compose.ci.yml : Jenkins + SonarQube
```

## Choix notables

- **React plutôt que Streamlit** : rendu plus fin (carte canvas de ~5 000 points, graphiques interactifs,
  fiches véhicule avec historique), séparation nette UI / API. La logique (seuils, filtres, requêtes) est isolée
  dans `frontend/src/lib` pour être testée.
- **nginx relaie `/api`** vers FastAPI : même origine (pas de CORS), une seule URL publique.
- **Tri par batterie croissante** côté API : la liste « À recharger » est immédiate.
- **Injection de dépendances** (`create_app(repository, history)`, `ETLPipeline(sources, postgres, cassandra)`) :
  tests sans base réelle, couverture élevée.
- **Connexions Cassandra paresseuses** : l'ETL et l'API démarrent même si le cluster n'est pas prêt
  et se reconnectent ensuite (démarrage ordonné du StatefulSet).
