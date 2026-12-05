"""Application FastAPI : `uvicorn backend.app.main:app`.

Documentation interactive : /docs (Swagger) et /redoc.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app import analytics, schemas
from backend.app.filters import VehicleFilters, vehicle_filters
from backend.app.metrics import DEPENDENCY_UP, LAST_INGESTION, MetricsMiddleware, metrics_response
from backend.app.repository import History, Repository, default_since

logger = logging.getLogger("backend")
VERSION = os.getenv("APP_VERSION", "dev")
MAX_VEHICLES = 10_000


def _build_dependencies() -> tuple[Repository, History | None]:  # pragma: no cover - câblage réel
    from psycopg_pool import ConnectionPool

    from backend.app.repository import CassandraHistory, PostgresRepository
    from data_pipeline.config import load_settings

    settings = load_settings()
    pool = ConnectionPool(settings.postgres_dsn, min_size=1, max_size=10, open=False, timeout=10)
    pool.open(wait=False)
    history = None
    if settings.cassandra_enabled:
        from data_pipeline.storage.cassandra import connect_session

        history = CassandraHistory(
            lambda: connect_session(settings), settings.cassandra_keyspace,
            os.getenv("CASSANDRA_READ_CONSISTENCY", "LOCAL_ONE"),
        )
    return PostgresRepository(pool), history


router = APIRouter()


def repo(request: Request) -> Repository:
    return request.app.state.repository


async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Erreur non gérée : %s", exc)
    return JSONResponse(status_code=503, content={"detail": "Service de données indisponible"})


@router.get("/api/live", tags=["supervision"])
def live() -> dict[str, str]:
    """Sonde de vivacité : le processus répond (ne dépend d'aucune base)."""
    return {"status": "alive"}

def _cassandra_state(hist: History | None) -> str:
    if hist is None:
        return "disabled"
    return "ok" if hist.ping() else "error"


def _overall_status(pg_ok: bool, cassandra: str) -> str:
    if not pg_ok:
        return "down"
    return "degraded" if cassandra == "error" else "ok"


@router.get("/api/health", response_model=schemas.Health, tags=["supervision"])
def health(request: Request, r: Repository = Depends(repo)) -> Any:
    """État de l'API et de ses dépendances. 200 si PostgreSQL répond, 503 sinon."""
    pg_ok = r.ping()
    cassandra = _cassandra_state(request.app.state.history)
    DEPENDENCY_UP.labels("postgres").set(1 if pg_ok else 0)
    DEPENDENCY_UP.labels("cassandra").set(1 if cassandra == "ok" else 0)
    run = r.latest_run() if pg_ok else None
    last = run.get("last_success_ts") if run else None
    if last:
        LAST_INGESTION.set(last.timestamp())
    body = schemas.Health(status=_overall_status(pg_ok, cassandra), postgres="ok" if pg_ok else "error",
                          cassandra=cassandra, last_ingestion=last, version=VERSION)
    return JSONResponse(status_code=200 if pg_ok else 503, content=body.model_dump(mode="json"))


@router.get("/api/kpis", response_model=schemas.Kpis, tags=["flotte"])
def kpis(filters: VehicleFilters = Depends(vehicle_filters), r: Repository = Depends(repo)) -> Any:
    """Les 8 indicateurs du dashboard, calculés sur les véhicules filtrés."""
    vehicles = r.list_vehicles(filters)
    latest = r.latest_stats()
    return {**analytics.compute_kpis(vehicles), "snapshot_ts": latest["snapshot_ts"] if latest else None}

@router.get("/api/vehicles", response_model=schemas.VehicleList, tags=["flotte"])
def vehicles(
    filters: VehicleFilters = Depends(vehicle_filters),
    limit: int = Query(MAX_VEHICLES, ge=1, le=MAX_VEHICLES),
    r: Repository = Depends(repo),
) -> Any:
    """Véhicules courants (triés par batterie croissante) pour la carte et la liste."""
    rows = r.list_vehicles(filters)
    return {"count": min(len(rows), limit), "total_matching": len(rows), "items": rows[:limit]}

@router.get("/api/vehicles/{bike_id}", response_model=schemas.Vehicle, tags=["flotte"])
def vehicle(bike_id: str = Path(..., max_length=64), r: Repository = Depends(repo)) -> Any:
    row = r.get_vehicle(bike_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Véhicule introuvable dans le dernier snapshot")
    return row

@router.get("/api/vehicles/{bike_id}/history", response_model=schemas.VehicleHistory, tags=["historique"])
def vehicle_history(
    request: Request,
    bike_id: str = Path(..., max_length=64),
    limit: int = Query(96, ge=1, le=2000),
) -> Any:
    """Historique d'un véhicule, lu dans Cassandra (snapshots les plus récents d'abord)."""
    hist: History | None = request.app.state.history
    if hist is None:
        raise HTTPException(status_code=503, detail="Historique Cassandra indisponible")
    return {"bike_id": bike_id, "points": hist.vehicle_history(bike_id, limit)}

@router.get("/api/stats/distributions", response_model=schemas.Distributions, tags=["statistiques"])
def stats_distributions(filters: VehicleFilters = Depends(vehicle_filters), r: Repository = Depends(repo)) -> Any:
    """Histogrammes batterie/autonomie et répartitions statut, niveau de batterie, type."""
    return analytics.distributions(r.list_vehicles(filters))

@router.get("/api/stats/timeseries", response_model=schemas.Timeseries, tags=["statistiques"])
def stats_timeseries(hours: int = Query(24, ge=1, le=24 * 30), r: Repository = Depends(repo)) -> Any:
    """Évolution de la flotte (batterie moyenne, critiques, météo) sur la période demandée."""
    return {"hours": hours, "points": r.timeseries(default_since(hours))}

@router.get("/api/vehicle-types", tags=["référentiels"])
def vehicle_types(r: Repository = Depends(repo)) -> list[dict[str, Any]]:
    return r.vehicle_types()

@router.get("/api/weather/current", response_model=schemas.Weather, tags=["météo"])
def weather(r: Repository = Depends(repo)) -> Any:
    latest = r.latest_stats()
    if latest is None:
        raise HTTPException(status_code=404, detail="Aucun snapshot disponible")
    return latest

@router.get("/api/ingestion/latest", response_model=schemas.IngestionStatus, tags=["supervision"])
def ingestion(r: Repository = Depends(repo)) -> Any:
    """Dernière exécution du pipeline (date de dernière ingestion affichée par le dashboard)."""
    run = r.latest_run()
    if run is None:
        raise HTTPException(status_code=404, detail="Aucune ingestion enregistrée")
    return run

@router.get("/metrics", include_in_schema=False)
def metrics() -> Any:
    return metrics_response()


def create_app(repository: Repository | None = None, history: History | None = None) -> FastAPI:
    """Assemble l'application ; les dépendances sont injectables (tests) ou créées au démarrage."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.repository is None:  # pragma: no cover - câblage réel
            app.state.repository, app.state.history = _build_dependencies()
        yield

    app = FastAPI(
        title="Urban Mobility Intelligence API",
        description="KPI, véhicules, distributions et séries temporelles de la flotte Dott à Paris.",
        version=VERSION,
        lifespan=lifespan,
    )
    app.state.repository = repository
    app.state.history = history

    origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"], allow_headers=["*"])
    app.add_middleware(MetricsMiddleware)
    app.add_exception_handler(Exception, _unhandled)
    app.include_router(router)
    return app


app = create_app()
