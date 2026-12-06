"""Consulta síncrona del pronóstico de 72 horas a Open-Meteo."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
from pydantic import ValidationError

from app.contrato import Clima
from app.ia import demo

URL_OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
HORIZONTE_HORAS = 72
TIMEOUT_SEGUNDOS = 10.0
MAX_INTENTOS = 2  # 1 intento inicial + 1 reintento ante error de red o 5xx


class ErrorClima(RuntimeError):
    """Fallo al consultar o parsear el pronóstico de Open-Meteo."""


def _consultar_open_meteo(cliente: httpx.Client, params: dict[str, object]) -> dict:
    ultimo_error: Exception | None = None

    for _ in range(MAX_INTENTOS):
        try:
            respuesta = cliente.get(
                URL_OPEN_METEO,
                params=params,
                timeout=TIMEOUT_SEGUNDOS,
            )
        except httpx.RequestError as exc:
            ultimo_error = exc
            continue

        if respuesta.status_code >= 500:
            ultimo_error = ErrorClima(
                f"Open-Meteo respondió HTTP {respuesta.status_code}"
            )
            continue

        if not respuesta.is_success:
            raise ErrorClima(
                f"Open-Meteo rechazó la solicitud con HTTP {respuesta.status_code}"
            )

        try:
            datos = respuesta.json()
        except ValueError as exc:
            raise ErrorClima("Respuesta JSON inválida de Open-Meteo") from exc

        if not isinstance(datos, dict):
            raise ErrorClima("Formato inesperado en la respuesta de Open-Meteo")
        return datos

    raise ErrorClima(
        f"Falló la consulta a Open-Meteo tras {MAX_INTENTOS} intentos: {ultimo_error}"
    ) from ultimo_error


def obtener_clima(
    lat: float,
    lng: float,
    *,
    http: httpx.Client | None = None,
    ahora: datetime | None = None,
) -> Clima:
    """Obtiene ráfaga máxima y lluvia acumulada de las próximas 72 h en Open-Meteo.

    Con DEMO=1 se graba y reproduce por coordenadas (≈100 m); al reproducir, las horas se
    trasladan al momento actual (app.ia.demo.rebasar_clima).
    """
    return demo.con_cache(
        "clima",
        demo.clave_coordenadas(lat, lng),
        lambda: _obtener_clima_real(lat, lng, http=http, ahora=ahora),
        Clima,
        al_reproducir=lambda c: demo.rebasar_clima(c, ahora),
    )


def _obtener_clima_real(
    lat: float,
    lng: float,
    *,
    http: httpx.Client | None,
    ahora: datetime | None,
) -> Clima:
    params: dict[str, object] = {
        "latitude": lat,
        "longitude": lng,
        "hourly": "wind_gusts_10m,precipitation",
        "forecast_hours": HORIZONTE_HORAS,
        "timezone": "auto",
        "wind_speed_unit": "kmh",
    }

    if http is None:
        with httpx.Client(timeout=TIMEOUT_SEGUNDOS) as cliente:
            datos = _consultar_open_meteo(cliente, params)
    else:
        datos = _consultar_open_meteo(http, params)

    offset_segundos = datos.get("utc_offset_seconds", 0)
    if isinstance(offset_segundos, bool) or not isinstance(offset_segundos, (int, float)):
        raise ErrorClima(f"utc_offset_seconds inválido: {offset_segundos!r}")
    tz = timezone(timedelta(seconds=int(offset_segundos)))

    hourly = datos.get("hourly")
    if not isinstance(hourly, dict):
        raise ErrorClima("La respuesta de Open-Meteo no contiene bloque 'hourly'")

    horas = hourly.get("time")
    rafagas = hourly.get("wind_gusts_10m")
    precipitaciones = hourly.get("precipitation")
    if (
        not isinstance(horas, list)
        or not isinstance(rafagas, list)
        or not isinstance(precipitaciones, list)
    ):
        raise ErrorClima("Series horarias incompletas en la respuesta de Open-Meteo")

    pares_rafaga = [
        (hora, float(valor))
        for hora, valor in zip(horas, rafagas)
        if hora is not None and valor is not None
    ]
    if not pares_rafaga:
        raise ErrorClima("Open-Meteo no devolvió valores de ráfagas de viento")

    hora_max_str, rafaga_max = max(pares_rafaga, key=lambda par: par[1])
    try:
        hora_rafaga_max = datetime.fromisoformat(str(hora_max_str))
    except ValueError as exc:
        raise ErrorClima(f"Fecha horaria inválida en Open-Meteo: {hora_max_str!r}") from exc

    # Open-Meteo con timezone=auto entrega horas locales sin offset; agregamos el de utc_offset_seconds.
    if hora_rafaga_max.tzinfo is None:
        hora_rafaga_max = hora_rafaga_max.replace(tzinfo=tz)

    precipitacion_total = round(
        sum(float(valor) for valor in precipitaciones if valor is not None),
        1,
    )
    consultado_en = ahora if ahora is not None else datetime.now(tz)

    try:
        return Clima(
            fuente="open-meteo",
            horizonte_h=HORIZONTE_HORAS,
            rafaga_max_kmh=rafaga_max,
            hora_rafaga_max=hora_rafaga_max,
            precipitacion_total_mm=precipitacion_total,
            consultado_en=consultado_en,
        )
    except ValidationError as exc:
        raise ErrorClima(f"Datos climáticos inválidos según el contrato: {exc}") from exc
