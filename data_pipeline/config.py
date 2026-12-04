"""Configuration du pipeline, lue exclusivement depuis les variables d'environnement.

Aucune valeur sensible n'a de valeur par défaut réelle : les mots de passe
proviennent d'un fichier .env local (non versionné) ou d'un Secret Kubernetes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env_list(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    # Collecte
    ingest_interval_seconds: int = 300
    http_timeout_seconds: int = 20
    http_retries: int = 3
    weather_latitude: float = 48.8566
    weather_longitude: float = 2.3522

    # PostgreSQL
    postgres_dsn: str = ""

    # Cassandra
    cassandra_enabled: bool = True
    cassandra_hosts: list[str] = field(default_factory=lambda: ["localhost"])
    cassandra_port: int = 9042
    cassandra_keyspace: str = "mobility"
    cassandra_datacenter: str = "datacenter1"
    cassandra_replication_factor: int = 1
    cassandra_write_consistency: str = "LOCAL_QUORUM"
    cassandra_username: str = ""
    cassandra_password: str = ""
    history_ttl_seconds: int = 30 * 24 * 3600

    # Observabilité
    metrics_port: int = 8001


def build_postgres_dsn() -> str:
    """Construit le DSN PostgreSQL à partir des variables POSTGRES_*."""
    explicit = os.getenv("POSTGRES_DSN")
    if explicit:
        return explicit
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    database = os.getenv("POSTGRES_DB", "mobility")
    user = os.getenv("POSTGRES_USER", "mobility")
    password = os.getenv("POSTGRES_PASSWORD", "")
    return f"host={host} port={port} dbname={database} user={user} password={password}"


def load_settings() -> Settings:
    return Settings(
        ingest_interval_seconds=int(os.getenv("INGEST_INTERVAL_SECONDS", "300")),
        http_timeout_seconds=int(os.getenv("HTTP_TIMEOUT_SECONDS", "20")),
        http_retries=int(os.getenv("HTTP_RETRIES", "3")),
        weather_latitude=float(os.getenv("WEATHER_LATITUDE", "48.8566")),
        weather_longitude=float(os.getenv("WEATHER_LONGITUDE", "2.3522")),
        postgres_dsn=build_postgres_dsn(),
        cassandra_enabled=os.getenv("CASSANDRA_ENABLED", "true").lower() == "true",
        cassandra_hosts=_env_list("CASSANDRA_HOSTS", "localhost"),
        cassandra_port=int(os.getenv("CASSANDRA_PORT", "9042")),
        cassandra_keyspace=os.getenv("CASSANDRA_KEYSPACE", "mobility"),
        cassandra_datacenter=os.getenv("CASSANDRA_DATACENTER", "datacenter1"),
        cassandra_replication_factor=int(os.getenv("CASSANDRA_REPLICATION_FACTOR", "1")),
        cassandra_write_consistency=os.getenv("CASSANDRA_WRITE_CONSISTENCY", "LOCAL_QUORUM"),
        cassandra_username=os.getenv("CASSANDRA_USERNAME", ""),
        cassandra_password=os.getenv("CASSANDRA_PASSWORD", ""),
        history_ttl_seconds=int(os.getenv("HISTORY_TTL_SECONDS", str(30 * 24 * 3600))),
        metrics_port=int(os.getenv("METRICS_PORT", "8001")),
    )
