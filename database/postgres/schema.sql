-- Schéma PostgreSQL : données courantes, agrégats et journal d'ingestion.
-- Idempotent : exécuté par le pipeline au démarrage (CREATE ... IF NOT EXISTS).

-- Journal de chaque exécution du pipeline (traçabilité + fraîcheur des données)
CREATE TABLE IF NOT EXISTS ingestion_runs (
    id              BIGSERIAL PRIMARY KEY,
    snapshot_ts     TIMESTAMPTZ NOT NULL,
    status          TEXT        NOT NULL CHECK (status IN ('success', 'partial', 'failed')),
    raw_count       INTEGER     NOT NULL DEFAULT 0,
    valid_count     INTEGER     NOT NULL DEFAULT 0,
    rejected_count  INTEGER     NOT NULL DEFAULT 0,
    duration_ms     INTEGER,
    weather_ok      BOOLEAN     NOT NULL DEFAULT FALSE,
    cassandra_ok    BOOLEAN     NOT NULL DEFAULT FALSE,
    error           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_ingestion_runs_snapshot ON ingestion_runs (snapshot_ts DESC);

-- Référentiel des types de véhicules (GBFS vehicle_types)
CREATE TABLE IF NOT EXISTS vehicle_types (
    vehicle_type_id   TEXT PRIMARY KEY,
    form_factor       TEXT,
    propulsion_type   TEXT,
    max_range_km      DOUBLE PRECISION,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- État courant de la flotte : 1 ligne par véhicule présent dans le dernier snapshot
CREATE TABLE IF NOT EXISTS vehicles_current (
    bike_id          TEXT PRIMARY KEY,
    vehicle_type_id  TEXT             NOT NULL,
    lat              DOUBLE PRECISION NOT NULL,
    lon              DOUBLE PRECISION NOT NULL,
    battery_pct      DOUBLE PRECISION CHECK (battery_pct BETWEEN 0 AND 100),
    range_km         DOUBLE PRECISION CHECK (range_km >= 0),
    is_disabled      BOOLEAN          NOT NULL,
    is_reserved      BOOLEAN          NOT NULL,
    is_available     BOOLEAN          NOT NULL,
    battery_level    TEXT             NOT NULL,
    status           TEXT             NOT NULL,
    last_reported    TIMESTAMPTZ,
    snapshot_ts      TIMESTAMPTZ      NOT NULL,
    updated_at       TIMESTAMPTZ      NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_vehicles_battery ON vehicles_current (battery_pct);
CREATE INDEX IF NOT EXISTS idx_vehicles_status ON vehicles_current (status);

-- Agrégats par snapshot (séries temporelles du dashboard), enrichis avec la météo
CREATE TABLE IF NOT EXISTS fleet_stats (
    snapshot_ts       TIMESTAMPTZ PRIMARY KEY,
    total             INTEGER NOT NULL,
    available         INTEGER NOT NULL,
    disabled          INTEGER NOT NULL,
    reserved          INTEGER NOT NULL,
    critical          INTEGER NOT NULL,
    low               INTEGER NOT NULL,
    avg_battery       DOUBLE PRECISION,
    avg_range_km      DOUBLE PRECISION,
    temperature_c     DOUBLE PRECISION,
    humidity_pct      DOUBLE PRECISION,
    precipitation_mm  DOUBLE PRECISION,
    wind_speed_kmh    DOUBLE PRECISION
);
