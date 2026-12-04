"""Extraction : appels aux API Dott GBFS et Open-Meteo avec ré-essais.

S'appuie sur les clients du starter kit (`starter.api`) et ajoute une
politique de ré-essai à délai exponentiel pour absorber les indisponibilités
temporaires (timeouts, 5xx, JSON invalide).
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, TypeVar

from starter.api.dott_api import GBFSError, get_feed, get_vehicles
from starter.api.weather_api import WeatherAPIError, get_current_weather

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ExtractionError(RuntimeError):
    """Une source n'a pas pu être lue après tous les ré-essais."""


def with_retries(
    func: Callable[[], T],
    *,
    retries: int = 3,
    base_delay: float = 1.0,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
    sleep: Callable[[float], None] = time.sleep,
    label: str = "source",
) -> T:
    """Exécute `func` avec au plus `retries` tentatives (backoff exponentiel)."""
    if retries < 1:
        raise ValueError("retries doit être >= 1")
    last_error: BaseException | None = None
    for attempt in range(1, retries + 1):
        try:
            return func()
        except retry_on as exc:  # noqa: PERF203 - boucle de ré-essai volontaire
            last_error = exc
            logger.warning("%s : tentative %d/%d échouée (%s)", label, attempt, retries, exc)
            if attempt < retries:
                sleep(base_delay * 2 ** (attempt - 1))
    raise ExtractionError(f"{label} indisponible après {retries} tentatives : {last_error}")


def extract_vehicles(retries: int = 3, sleep: Callable[[float], None] = time.sleep) -> list[dict[str, Any]]:
    return with_retries(get_vehicles, retries=retries, retry_on=(GBFSError,), sleep=sleep, label="Dott GBFS")


def extract_vehicle_types(retries: int = 3, sleep: Callable[[float], None] = time.sleep) -> dict[str, dict[str, Any]]:
    """Référentiel des types de véhicules (facultatif : un échec n'est pas bloquant)."""
    try:
        payload = with_retries(
            lambda: get_feed("vehicle_types"), retries=retries, retry_on=(GBFSError,), sleep=sleep,
            label="Dott vehicle_types",
        )
    except ExtractionError as exc:
        logger.warning("Référentiel vehicle_types indisponible : %s", exc)
        return {}
    types = payload.get("data", {}).get("vehicle_types", [])
    if not isinstance(types, list):
        return {}
    return {str(t["vehicle_type_id"]): t for t in types if isinstance(t, dict) and t.get("vehicle_type_id")}


def extract_weather(
    latitude: float,
    longitude: float,
    retries: int = 3,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any] | None:
    """Météo courante. Retourne None si indisponible : l'ingestion véhicules continue sans enrichissement."""
    try:
        return with_retries(
            lambda: get_current_weather(latitude=latitude, longitude=longitude),
            retries=retries, retry_on=(WeatherAPIError,), sleep=sleep, label="Open-Meteo",
        )
    except ExtractionError as exc:
        logger.warning("Météo indisponible, snapshot sans enrichissement : %s", exc)
        return None
