"""Pruebas unitarias de clima.py usando respx (sin llamadas reales a red)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from app.contrato import Clima
from app.ia.clima import ErrorClima, URL_OPEN_METEO, obtener_clima

TZ_CL = timezone(timedelta(hours=-3))


def _payload_open_meteo() -> dict:
    return {
        "latitude": -38.75,
        "longitude": -72.625,
        "utc_offset_seconds": -10800,
        "timezone": "America/Santiago",
        "timezone_abbreviation": "GMT-3",
        "hourly_units": {
            "time": "iso8601",
            "wind_gusts_10m": "km/h",
            "precipitation": "mm",
        },
        "hourly": {
            "time": [
                "2026-12-06T12:00",
                "2026-12-06T13:00",
                "2026-12-07T15:00",
                "2026-12-07T16:00",
            ],
            "wind_gusts_10m": [21.3, None, 68.4, 42.0],
            "precipitation": [0.2, None, 14.35, 7.55],
        },
    }


@respx.mock
def test_obtener_clima_parsea_respuesta_realista_con_nulls() -> None:
    ruta = respx.get(URL_OPEN_METEO).mock(
        return_value=httpx.Response(200, json=_payload_open_meteo())
    )
    ahora = datetime(2026, 12, 6, 10, 14, 5, tzinfo=TZ_CL)

    with httpx.Client() as cliente:
        clima = obtener_clima(-38.7359, -72.5904, http=cliente, ahora=ahora)

    assert isinstance(clima, Clima)
    assert clima.fuente == "open-meteo"
    assert clima.horizonte_h == 72
    assert clima.rafaga_max_kmh == 68.4
    assert clima.hora_rafaga_max == datetime(2026, 12, 7, 15, 0, tzinfo=TZ_CL)
    assert clima.hora_rafaga_max.utcoffset() == timedelta(hours=-3)
    assert clima.precipitacion_total_mm == 22.1
    assert clima.consultado_en == ahora

    assert ruta.call_count == 1
    params = ruta.calls.last.request.url.params
    assert params["latitude"] == "-38.7359"
    assert params["longitude"] == "-72.5904"
    assert params["hourly"] == "wind_gusts_10m,precipitation"
    assert params["forecast_hours"] == "72"
    assert params["timezone"] == "auto"
    assert params["wind_speed_unit"] == "kmh"


@respx.mock
def test_reintenta_tras_500_y_luego_ok() -> None:
    ruta = respx.get(URL_OPEN_METEO).mock(
        side_effect=[
            httpx.Response(500, text="Internal Server Error"),
            httpx.Response(200, json=_payload_open_meteo()),
        ]
    )

    with httpx.Client() as cliente:
        clima = obtener_clima(-38.7359, -72.5904, http=cliente)

    assert ruta.call_count == 2
    assert clima.rafaga_max_kmh == 68.4
    assert clima.consultado_en.tzinfo is not None
    assert clima.consultado_en.utcoffset() == timedelta(hours=-3)


@respx.mock
def test_reintenta_tras_error_de_red_y_luego_ok() -> None:
    ruta = respx.get(URL_OPEN_METEO).mock(
        side_effect=[
            httpx.ConnectTimeout("timeout"),
            httpx.Response(200, json=_payload_open_meteo()),
        ]
    )

    clima = obtener_clima(-38.7359, -72.5904)

    assert ruta.call_count == 2
    assert clima.rafaga_max_kmh == 68.4


@respx.mock
def test_dos_fallos_5xx_lanzan_error_clima() -> None:
    ruta = respx.get(URL_OPEN_METEO).mock(
        side_effect=[
            httpx.Response(502, text="Bad Gateway"),
            httpx.Response(503, text="Service Unavailable"),
        ]
    )

    with pytest.raises(ErrorClima):
        obtener_clima(-38.7359, -72.5904)

    assert ruta.call_count == 2


@respx.mock
def test_dos_errores_de_red_lanzan_error_clima() -> None:
    ruta = respx.get(URL_OPEN_METEO).mock(
        side_effect=[
            httpx.ReadTimeout("timeout 1"),
            httpx.ReadTimeout("timeout 2"),
        ]
    )

    with pytest.raises(ErrorClima):
        obtener_clima(-38.7359, -72.5904)

    assert ruta.call_count == 2


@respx.mock
def test_error_4xx_no_reintenta() -> None:
    ruta = respx.get(URL_OPEN_METEO).mock(
        return_value=httpx.Response(400, json={"error": True, "reason": "bad coords"})
    )

    with pytest.raises(ErrorClima, match="400"):
        obtener_clima(999.0, 999.0)

    assert ruta.call_count == 1


@respx.mock
def test_series_sin_datos_de_rafaga_lanzan_error_clima() -> None:
    payload = _payload_open_meteo()
    payload["hourly"]["wind_gusts_10m"] = [None, None, None, None]
    respx.get(URL_OPEN_METEO).mock(return_value=httpx.Response(200, json=payload))

    with pytest.raises(ErrorClima):
        obtener_clima(-38.7359, -72.5904)
