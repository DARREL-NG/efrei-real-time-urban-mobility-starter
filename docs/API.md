# API FastAPI

Documentation interactive : `/docs` (Swagger UI), `/redoc`, schéma `/openapi.json`.

| Méthode & chemin | Description | Source |
|---|---|---|
| `GET /api/live` | Vivacité du processus (sonde liveness) | — |
| `GET /api/health` | `status` ok/degraded/down, état PostgreSQL et Cassandra, dernière ingestion. **503** si PostgreSQL KO | PG + Cassandra |
| `GET /api/kpis` | 8 KPI : total, disponibles, batterie moyenne, critiques, faibles, désactivés, réservés, autonomie moyenne | PG |
| `GET /api/vehicles` | Véhicules filtrés, triés par batterie croissante (`limit` ≤ 10 000) | PG |
| `GET /api/vehicles/{bike_id}` | Fiche d'un véhicule (**404** si absent) | PG |
| `GET /api/vehicles/{bike_id}/history?limit=96` | Derniers snapshots du véhicule (**503** si Cassandra indisponible) | Cassandra |
| `GET /api/stats/distributions` | Histogrammes batterie (10 %) et autonomie (10 km), répartitions statut / niveau / type | PG |
| `GET /api/stats/timeseries?hours=24` | Évolution batterie moyenne, critiques, faibles, météo (1 h à 30 j) | PG |
| `GET /api/weather/current` | Météo du dernier snapshot | PG |
| `GET /api/vehicle-types` | Types présents et effectifs | PG |
| `GET /api/ingestion/latest` | Dernière exécution du pipeline + dernier succès | PG |
| `GET /metrics` | Métriques Prometheus | — |

## Filtres communs (`/api/kpis`, `/api/vehicles`, `/api/stats/distributions`)

| Paramètre | Type | Exemple |
|---|---|---|
| `min_battery`, `max_battery` | 0–100 | `max_battery=19.99` |
| `min_range_km`, `max_range_km` | ≥ 0 | `min_range_km=10` |
| `available` | bool | `available=true` |
| `vehicle_type` | texte | `vehicle_type=dott_bicycle` |
| `battery_level` | `critical` \| `low` \| `ok` \| `unknown` | `battery_level=critical` |
| `status` | `available` \| `reserved` \| `disabled` | `status=disabled` |

Validation : bornes incohérentes (`min > max`) ou valeurs hors domaine → **422** avec détail.
Toutes les valeurs sont passées en paramètres SQL (aucune concaténation). Erreur interne → **503**
générique, sans fuite de détails (journalisée côté serveur).

Cas d'usage « batterie < 20 % » : `GET /api/vehicles?battery_level=critical`.
