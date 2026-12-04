# Supervision technique (Prometheus / Grafana)

## Dashboard métier ≠ supervision technique

| | Dashboard métier (React) | Supervision (Grafana) |
|---|---|---|
| Public | exploitants de la flotte | équipe technique / DevOps |
| Question | « Quels vélos recharger ? Où ? » | « La plateforme fonctionne-t-elle ? » |
| Données | véhicules, batteries, météo (PostgreSQL / Cassandra via l'API) | métriques des services, du pipeline, de Kubernetes |
| Exemple | 478 vélos < 20 % | ingestion vieille de 12 min, nœud Cassandra non prêt |

## Métriques collectées

| Source | Métriques | Exposition |
|---|---|---|
| API FastAPI | `api_requests_total{method,route,status}`, `api_request_duration_seconds` (histogramme), `api_dependency_up{dependency=postgres\|cassandra}`, `api_last_ingestion_timestamp_seconds` | `:8000/metrics` |
| Pipeline ETL | `etl_runs_total{status}`, `etl_run_duration_seconds`, `etl_last_success_timestamp_seconds`, `etl_vehicles{kind}`, `etl_cassandra_write_ok`, `etl_weather_ok` | `:8001/metrics` |
| kube-state-metrics | pods prêts, réplicas StatefulSet/Deployments, redémarrages, limites | Kubernetes |
| cAdvisor (kubelet) | CPU et mémoire par conteneur | Kubernetes |

Prometheus (`k8s/monitoring/prometheus.yaml`) découvre les pods annotés `prometheus.io/scrape: "true"`
(jobs `mobility-backend`, `mobility-etl`), kube-state-metrics, et cAdvisor via le proxy de l'API server.

## Dashboard Grafana « Urban Mobility — Supervision technique »

Provisionné automatiquement (`monitoring/grafana/dashboards/urban-mobility-ops.json`) :

- **Application & pipeline** : API / ETL UP, PostgreSQL et Cassandra vus par l'API, âge de la dernière
  ingestion (orange > 10 min, rouge > 15 min), taux d'erreurs 5xx, débit et latence p50/p95 par route,
  exécutions ETL par statut, véhicules du dernier snapshot, durée ETL.
- **Kubernetes & Cassandra** : nœuds Cassandra prêts (3 attendus, orange à 2), pods non prêts, redémarrages,
  disponibilité des Deployments, état de chaque pod, CPU et mémoire par pod.

### Identifier un incident

| Situation | Indicateur |
|---|---|
| Pod indisponible | « Pods non prêts » > 0 ; courbe du pod à 0 dans « État des pods » ; alerte `PodNotReady` |
| Instance Cassandra injoignable | « Nœuds Cassandra prêts » < 3 ; « Cassandra (vu par l'API) » DOWN ; alertes `CassandraReplicaMissing`, `CassandraWriteFailing` |
| Dégradation des ressources | « Mémoire par pod » proche de la limite ; alerte `ContainerMemoryHigh` (> 90 %) ; redémarrages |
| Pipeline bloqué | « Âge de la dernière ingestion » rouge ; alerte `IngestionStale` |

Règles d'alerte : `monitoring/prometheus/alerts.yml` (visibles dans Prometheus → *Alerts*).

## Accès

| Environnement | Prometheus | Grafana |
|---|---|---|
| docker compose | http://localhost:9090 | http://localhost:3000 |
| Kubernetes (kind) | http://localhost:30090 | http://localhost:30030 |

Compte Grafana : `admin` / valeur de `GRAFANA_ADMIN_PASSWORD` (Secret Kubernetes ou `.env`).
