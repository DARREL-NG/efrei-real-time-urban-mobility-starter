-- Schéma Cassandra : historisation des snapshots.
-- Le keyspace est créé par le pipeline avec le facteur de réplication configuré
-- (CASSANDRA_REPLICATION_FACTOR : 3 sur le cluster Kubernetes à 3 nœuds) :
--
--   CREATE KEYSPACE IF NOT EXISTS mobility
--     WITH replication = {'class': 'NetworkTopologyStrategy', 'datacenter1': 3};
--
-- {keyspace} est remplacé à l'exécution.

-- Historique d'un véhicule : partition = bike_id, tri par date décroissante.
-- Requête cible : "les N derniers états du véhicule X". TTL 30 jours (borne la taille des partitions).
CREATE TABLE IF NOT EXISTS {keyspace}.vehicle_snapshots_by_vehicle (
    bike_id          text,
    snapshot_ts      timestamp,
    vehicle_type_id  text,
    lat              double,
    lon              double,
    battery_pct      double,
    range_km         double,
    is_disabled      boolean,
    is_reserved      boolean,
    status           text,
    last_reported    timestamp,
    PRIMARY KEY ((bike_id), snapshot_ts)
) WITH CLUSTERING ORDER BY (snapshot_ts DESC);

-- Agrégats de flotte par jour : partition = jour (au plus 288 lignes/jour à 5 min).
-- Requête cible : "évolution de la flotte sur la journée D".
CREATE TABLE IF NOT EXISTS {keyspace}.fleet_snapshots_by_day (
    day            date,
    snapshot_ts    timestamp,
    total          int,
    available      int,
    disabled       int,
    reserved       int,
    critical       int,
    low            int,
    avg_battery    double,
    avg_range_km   double,
    temperature_c  double,
    PRIMARY KEY ((day), snapshot_ts)
) WITH CLUSTERING ORDER BY (snapshot_ts DESC);
