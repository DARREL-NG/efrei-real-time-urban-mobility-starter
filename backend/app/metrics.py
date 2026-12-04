"""Instrumentation Prometheus de l'API (trafic, latence, erreurs, fraîcheur)."""
from __future__ import annotations

import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

REQUESTS = Counter("api_requests_total", "Requêtes HTTP traitées", ["method", "route", "status"])
LATENCY = Histogram(
    "api_request_duration_seconds", "Latence des requêtes HTTP", ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
DEPENDENCY_UP = Gauge("api_dependency_up", "Disponibilité des dépendances (1 = ok)", ["dependency"])
LAST_INGESTION = Gauge("api_last_ingestion_timestamp_seconds", "Horodatage du dernier snapshot vu par l'API")


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            # On utilise le gabarit de route (/api/vehicles/{bike_id}) pour borner la cardinalité.
            path = getattr(route, "path", "unmatched")
            if path != "/metrics":
                REQUESTS.labels(request.method, path, str(status)).inc()
                LATENCY.labels(request.method, path).observe(time.perf_counter() - started)


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
