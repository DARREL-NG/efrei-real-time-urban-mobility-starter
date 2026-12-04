"""Point d'entrée : `python -m data_pipeline [--once]`.

Sans argument, le pipeline tourne en continu toutes les INGEST_INTERVAL_SECONDS
(300 s = TTL annoncé par le flux GBFS Dott) et expose ses métriques Prometheus.
"""
from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from typing import Callable

from data_pipeline import metrics
from data_pipeline.config import Settings, load_settings
from data_pipeline.extract import extract_vehicle_types, extract_vehicles, extract_weather
from data_pipeline.pipeline import ETLPipeline, Sources
from data_pipeline.storage.postgres import PostgresLoader

logger = logging.getLogger("data_pipeline")


def build_cassandra_loader(settings: Settings, connect: Callable | None = None):
    """Crée le loader Cassandra ; None si désactivé ou injoignable (mode dégradé)."""
    if not settings.cassandra_enabled:
        return None
    from data_pipeline.storage.cassandra import CassandraLoader, connect_session

    try:
        session = (connect or connect_session)(settings)
        loader = CassandraLoader(
            session, settings.cassandra_keyspace, settings.cassandra_datacenter,
            settings.cassandra_replication_factor, settings.cassandra_write_consistency,
            settings.history_ttl_seconds,
        )
        loader.ensure_schema()
        return loader
    except Exception:
        logger.exception("Cassandra indisponible : historisation désactivée pour ce démarrage")
        return None


class LazyCassandraLoader:
    """Retente la connexion Cassandra à chaque snapshot tant qu'elle n'est pas établie.

    Sur Kubernetes, le pipeline peut démarrer avant que les 3 nœuds Cassandra soient prêts :
    l'historisation reprend automatiquement dès que le cluster répond.
    """

    def __init__(self, factory: Callable[[], object | None]):
        self._factory = factory
        self._loader = None

    def load_snapshot(self, vehicles, stats) -> int:
        if self._loader is None:
            self._loader = self._factory()
            if self._loader is None:
                raise ConnectionError("Cassandra indisponible")
        return self._loader.load_snapshot(vehicles, stats)


def build_pipeline(settings: Settings, postgres=None, cassandra=None) -> ETLPipeline:
    retries = settings.http_retries
    sources = Sources(
        vehicles=lambda: extract_vehicles(retries=retries),
        weather=lambda: extract_weather(settings.weather_latitude, settings.weather_longitude, retries=retries),
        vehicle_types=lambda: extract_vehicle_types(retries=retries),
    )
    return ETLPipeline(sources, postgres or PostgresLoader(settings.postgres_dsn), cassandra)


def run_forever(pipeline: ETLPipeline, interval: int, stop: threading.Event) -> None:
    while not stop.is_set():
        started = time.monotonic()
        result = pipeline.run_once()
        metrics.observe(result)
        stop.wait(max(1.0, interval - (time.monotonic() - started)))


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - câblage processus
    parser = argparse.ArgumentParser(description="Pipeline ETL Urban Mobility")
    parser.add_argument("--once", action="store_true", help="exécute un seul snapshot puis s'arrête")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()

    postgres = PostgresLoader(settings.postgres_dsn)
    for attempt in range(1, 31):
        try:
            postgres.ensure_schema()
            break
        except Exception as exc:
            logger.warning("PostgreSQL pas encore prêt (%d/30) : %s", attempt, exc)
            time.sleep(5)
    else:
        logger.error("PostgreSQL injoignable, arrêt")
        return 1

    cassandra = LazyCassandraLoader(lambda: build_cassandra_loader(settings)) if settings.cassandra_enabled else None
    pipeline = build_pipeline(settings, postgres, cassandra)
    if args.once:
        result = pipeline.run_once()
        return 0 if result.status != "failed" else 1

    from prometheus_client import start_http_server

    start_http_server(settings.metrics_port)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    logger.info("Pipeline démarré : intervalle %ss, métriques :%d", settings.ingest_interval_seconds,
                settings.metrics_port)
    run_forever(pipeline, settings.ingest_interval_seconds, stop)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
