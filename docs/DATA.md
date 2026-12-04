# Données : sources, transformations et modèles

## Sources (structure vérifiée le 04/12/2026)

| Source | Flux | Champs utilisés |
|---|---|---|
| Dott GBFS 2.3 | `gbfs.json` → `free_bike_status` (TTL 300 s) | `bike_id`, `vehicle_type_id`, `lat`, `lon`, `current_fuel_percent` (fraction 0..1), `current_range_meters`, `is_disabled`, `is_reserved`, `last_reported` (epoch s) |
| Dott GBFS 2.3 | `vehicle_types` | `vehicle_type_id`, `form_factor`, `propulsion_type`, `max_range_meters` |
| Open-Meteo | `/v1/forecast?current=…` | `temperature_2m`, `relative_humidity_2m`, `precipitation`, `wind_speed_10m`, `time` |

Observation réelle : ~4 950 véhicules, tous `dott_bicycle` (vélo à assistance électrique, autonomie max 100 km).
Les flux `station_*` décrivent des points virtuels et ne sont pas utilisés comme stations physiques.

## Règles de nettoyage et de normalisation (`data_pipeline/transform.py`)

| Contrôle | Règle | Traitement |
|---|---|---|
| Identifiant | `bike_id` absent ou vide | ligne rejetée (`missing_id`) |
| Doublons | même `bike_id` plusieurs fois | conservation de la remontée la plus récente (`duplicates`) |
| Coordonnées | non numériques ou hors emprise Île-de-France (lat 48.60–49.10, lon 1.90–2.80) | ligne rejetée (`invalid_coordinates`) |
| Batterie | `current_fuel_percent` ∈ [0, 1] → × 100 ; ∈ ]1, 100] accepté tel quel ; sinon nul | valeur nulle, véhicule conservé (`invalid_battery`) |
| Autonomie | `current_range_meters / 1000`, arrondi 0,01 km ; négatif → nul | valeur nulle (`invalid_range`) |
| Dates | epoch → datetime UTC ; invalide ou > maintenant + 1 h → nul | `invalid_last_reported` |
| Booléens | `true/1/yes` en texte ou numérique tolérés | — |
| Type | absent → `unknown` | — |
| Météo | humidité hors [0,100] ou précipitations < 0 → nul ; heure locale Europe/Paris | snapshot `partial` si météo indisponible |

Chaque exécution enregistre son rapport qualité dans `ingestion_runs` (bruts, valides, rejetés).

## Règles métier

| Indicateur | Règle |
|---|---|
| Niveau de batterie | **critique** < 20 % (rouge) · **faible** 20 à < 40 % (orange) · **correct** ≥ 40 % (vert) · inconnu si absent |
| Statut | `disabled` si désactivé (prioritaire), sinon `reserved` si réservé, sinon `available` |
| Disponibilité estimée | `not is_disabled and not is_reserved` |

> La disponibilité est une **estimation** fondée sur les indicateurs GBFS ; ce n'est pas une garantie de
> disponibilité commerciale (zone, état réel, politique tarifaire de l'opérateur ne sont pas connus).
> Les véhicules loués n'apparaissent pas dans `free_bike_status` : ils sortent de l'état courant au snapshot suivant.

## Modèle PostgreSQL (`database/postgres/schema.sql`)

| Table | Clé | Contenu |
|---|---|---|
| `vehicles_current` | `bike_id` | dernier état de chaque véhicule présent dans le flux (index batterie, statut) |
| `vehicle_types` | `vehicle_type_id` | référentiel GBFS |
| `fleet_stats` | `snapshot_ts` | agrégats par snapshot (total, disponibles, critiques, moyennes) + météo → séries temporelles |
| `ingestion_runs` | `id` | journal d'exécution (statut, volumes, durée, météo/Cassandra OK, erreur) |

Stratégie d'alimentation : upsert des véhicules du snapshot puis `DELETE … WHERE snapshot_ts < courant`,
dans la même transaction que l'insertion de l'agrégat.

## Modèle Cassandra (`database/cassandra/schema.cql`)

```sql
-- Requête : "les N derniers états du véhicule X"
vehicle_snapshots_by_vehicle  PRIMARY KEY ((bike_id), snapshot_ts)  CLUSTERING ORDER BY (snapshot_ts DESC)  TTL 30 j
-- Requête : "évolution de la flotte le jour D"
fleet_snapshots_by_day        PRIMARY KEY ((day), snapshot_ts)      CLUSTERING ORDER BY (snapshot_ts DESC)
```

- **Clé de partition** `bike_id` : distribution uniforme des ~5 000 véhicules sur l'anneau ; une partition
  croît de 288 lignes/jour, bornée à ~8 600 lignes par le TTL de 30 jours.
- **Clé de clustering** `snapshot_ts DESC` : lecture des derniers points sans tri.
- `fleet_snapshots_by_day` : partition journalière (288 lignes max), évite une partition unique non bornée.
- Écritures en `LOCAL_QUORUM`, lectures d'historique en `LOCAL_ONE` (cf. [CASSANDRA.md](CASSANDRA.md)).
