"""Geocodificación directa e inversa usando Nominatim (OpenStreetMap)."""

from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import dataclass

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

URL_NOMINATIM = "https://nominatim.openstreetmap.org"
TIMEOUT_SEGUNDOS = 6.0
INTERVALO_MIN_S = 1.0

_CLAVES_CALLE = ("road", "pedestrian", "footway", "path", "residential")
_CLAVES_COMUNA = ("city", "town", "village", "municipality", "suburb", "county")

_lock_throttle = threading.Lock()
_ultimo_llamado_mono: float | None = None


@dataclass(frozen=True)
class Lugar:
    """Resultado normalizado de geocodificación."""

    lat: float
    lng: float
    direccion: str
    comuna: str | None


def _limpiar_texto(valor: object) -> str | None:
    if isinstance(valor, str):
        limpio = valor.strip()
        return limpio or None
    if isinstance(valor, int) and not isinstance(valor, bool):
        return str(valor)
    return None


def _primer_campo(address: dict, claves: tuple[str, ...]) -> str | None:
    if not isinstance(address, dict):
        return None
    for clave in claves:
        valor = _limpiar_texto(address.get(clave))
        if valor:
            return valor
    return None


def _extraer_comuna(address: dict) -> str | None:
    # En el Gran Santiago, OSM pone la ciudad en "city" ("Santiago") y la comuna en
    # "suburb" ("Las Condes", "Providencia"…). En el resto del país la comuna es "city"/"town".
    if isinstance(address, dict) and _limpiar_texto(address.get("city")) == "Santiago":
        suburbio = _limpiar_texto(address.get("suburb"))
        if suburbio:
            return suburbio
    return _primer_campo(address, _CLAVES_COMUNA)


def formatear_direccion(address: dict, display_name: str = "") -> str:
    """Construye una dirección corta legible desde el bloque `address` de Nominatim."""
    calle = _primer_campo(address, _CLAVES_CALLE)
    numero = _limpiar_texto(address.get("house_number")) if isinstance(address, dict) else None
    comuna = _extraer_comuna(address)

    if calle:
        tramo_calle = f"{calle} {numero}" if numero else calle
        return f"{tramo_calle}, {comuna}" if comuna else tramo_calle

    if comuna:
        return comuna

    if isinstance(display_name, str):
        partes = [parte.strip() for parte in display_name.split(",") if parte.strip()]
        if partes:
            return ", ".join(partes[:2])

    return ""


def _esperar_turno() -> None:
    """Respeta la política de uso de Nominatim (máx. 1 solicitud por segundo)."""
    global _ultimo_llamado_mono
    if INTERVALO_MIN_S <= 0:
        return
    with _lock_throttle:
        ahora = time.monotonic()
        if _ultimo_llamado_mono is not None:
            faltante = INTERVALO_MIN_S - (ahora - _ultimo_llamado_mono)
            if faltante > 0:
                time.sleep(faltante)
                ahora = time.monotonic()
        _ultimo_llamado_mono = ahora


def _consultar_nominatim(
    ruta: str,
    params: dict[str, object],
    *,
    http: httpx.Client | None = None,
) -> object | None:
    url = f"{URL_NOMINATIM}/{ruta}"
    headers = {"User-Agent": settings.nominatim_user_agent}

    _esperar_turno()

    try:
        if http is None:
            with httpx.Client(timeout=TIMEOUT_SEGUNDOS) as cliente:
                respuesta = cliente.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=TIMEOUT_SEGUNDOS,
                )
        else:
            respuesta = http.get(
                url,
                params=params,
                headers=headers,
                timeout=TIMEOUT_SEGUNDOS,
            )
    except httpx.RequestError as exc:
        logger.warning("Error de red consultando Nominatim (%s): %s", ruta, exc)
        return None
    except Exception as exc:
        logger.warning("Error inesperado consultando Nominatim (%s): %s", ruta, exc)
        return None

    if not respuesta.is_success:
        logger.warning(
            "Nominatim (%s) respondió HTTP %s",
            ruta,
            respuesta.status_code,
        )
        return None

    try:
        return respuesta.json()
    except ValueError as exc:
        logger.warning("Respuesta JSON inválida desde Nominatim (%s): %s", ruta, exc)
        return None


def _parsear_coordenada(valor: object) -> float | None:
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numero):
        return None
    return numero


def direccion_desde_coordenadas(
    lat: float,
    lng: float,
    *,
    http: httpx.Client | None = None,
) -> Lugar | None:
    """Obtiene una dirección legible a partir de coordenadas GPS vía Nominatim `/reverse`."""
    params: dict[str, object] = {
        "format": "jsonv2",
        "lat": lat,
        "lon": lng,
        "zoom": 18,
        "addressdetails": 1,
        "accept-language": "es",
    }

    datos = _consultar_nominatim("reverse", params, http=http)
    if datos is None:
        return None

    if not isinstance(datos, dict):
        logger.warning("Nominatim (/reverse) devolvió formato inesperado: %s", type(datos).__name__)
        return None

    if "error" in datos:
        logger.warning(
            "Nominatim (/reverse) devolvió error para (%.5f, %.5f): %s",
            lat,
            lng,
            datos.get("error"),
        )
        return None

    if "address" not in datos and "display_name" not in datos:
        logger.warning("Nominatim (/reverse) devolvió respuesta sin campos de dirección")
        return None

    address_raw = datos.get("address")
    if address_raw is not None and not isinstance(address_raw, dict):
        logger.warning("Nominatim (/reverse) devolvió bloque 'address' inválido")
        return None
    address: dict = address_raw or {}

    display_raw = datos.get("display_name", "")
    display_name = display_raw if isinstance(display_raw, str) else ""

    comuna = _extraer_comuna(address)
    direccion = formatear_direccion(address, display_name)
    if not direccion:
        direccion = f"{lat:.5f}, {lng:.5f}"

    return Lugar(
        lat=float(lat),
        lng=float(lng),
        direccion=direccion,
        comuna=comuna,
    )


def buscar_direccion(
    texto: str,
    *,
    http: httpx.Client | None = None,
) -> Lugar | None:
    """Busca coordenadas y dirección normalizada en Chile a partir de texto libre."""
    if not isinstance(texto, str) or not texto.strip():
        return None

    consulta = texto.strip()
    params: dict[str, object] = {
        "format": "jsonv2",
        "q": consulta,
        "countrycodes": "cl",
        "limit": 1,
        "addressdetails": 1,
        "accept-language": "es",
    }

    datos = _consultar_nominatim("search", params, http=http)
    if datos is None:
        return None

    if isinstance(datos, dict) and "error" in datos:
        logger.warning(
            "Nominatim (/search) devolvió error para %r: %s",
            consulta,
            datos.get("error"),
        )
        return None

    if not isinstance(datos, list):
        logger.warning("Nominatim (/search) devolvió formato inesperado: %s", type(datos).__name__)
        return None

    if not datos:
        return None

    primero = datos[0]
    if not isinstance(primero, dict) or "error" in primero:
        logger.warning("Nominatim (/search) devolvió elemento inválido para %r", consulta)
        return None

    lat = _parsear_coordenada(primero.get("lat"))
    lng = _parsear_coordenada(primero.get("lon"))
    if lat is None or lng is None:
        logger.warning("Nominatim (/search) devolvió resultado sin coordenadas válidas para %r", consulta)
        return None

    address_raw = primero.get("address")
    address = address_raw if isinstance(address_raw, dict) else {}
    display_raw = primero.get("display_name", "")
    display_name = display_raw if isinstance(display_raw, str) else ""

    comuna = _extraer_comuna(address)
    direccion = formatear_direccion(address, display_name)
    if not direccion:
        direccion = f"{lat:.5f}, {lng:.5f}"

    return Lugar(
        lat=lat,
        lng=lng,
        direccion=direccion,
        comuna=comuna,
    )
