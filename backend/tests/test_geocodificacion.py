"""Pruebas unitarias de geocodificacion.py usando respx (sin llamadas reales a red)."""

from __future__ import annotations

import logging

import httpx
import pytest
import respx

from app.config import settings
from app.services import geocodificacion
from app.services.geocodificacion import (
    URL_NOMINATIM,
    Lugar,
    buscar_direccion,
    direccion_desde_coordenadas,
    formatear_direccion,
)

URL_REVERSE = f"{URL_NOMINATIM}/reverse"
URL_SEARCH = f"{URL_NOMINATIM}/search"


@pytest.fixture(autouse=True)
def _desactivar_throttle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(geocodificacion, "INTERVALO_MIN_S", 0.0)
    monkeypatch.setattr(geocodificacion, "_ultimo_llamado_mono", None)


@respx.mock
def test_reverse_ok_direccion_completa_y_headers() -> None:
    payload = {
        "lat": "-38.73591",
        "lon": "-72.59042",
        "display_name": "1234, Avenida Los Aromos, Temuco, Región de La Araucanía, Chile",
        "address": {
            "road": "Avenida Los Aromos",
            "house_number": "1234",
            "city": "Temuco",
            "country": "Chile",
        },
    }
    ruta = respx.get(URL_REVERSE).mock(return_value=httpx.Response(200, json=payload))

    with httpx.Client() as cliente:
        lugar = direccion_desde_coordenadas(-38.7359, -72.5904, http=cliente)

    assert lugar == Lugar(
        lat=-38.7359,
        lng=-72.5904,
        direccion="Avenida Los Aromos 1234, Temuco",
        comuna="Temuco",
    )

    assert ruta.call_count == 1
    req = ruta.calls.last.request
    params = req.url.params
    assert params["format"] == "jsonv2"
    assert params["lat"] == "-38.7359"
    assert params["lon"] == "-72.5904"
    assert params["zoom"] == "18"
    assert params["addressdetails"] == "1"
    assert params["accept-language"] == "es"
    assert req.headers["user-agent"] == settings.nominatim_user_agent


@respx.mock
def test_reverse_sin_numero_y_con_town() -> None:
    payload = {
        "display_name": "Camino al Volcán, Villarrica, Región de La Araucanía, Chile",
        "address": {
            "road": "Camino al Volcán",
            "town": "Villarrica",
        },
    }
    respx.get(URL_REVERSE).mock(return_value=httpx.Response(200, json=payload))

    lugar = direccion_desde_coordenadas(-39.28569, -72.2279)

    assert lugar == Lugar(
        lat=-39.28569,
        lng=-72.2279,
        direccion="Camino al Volcán, Villarrica",
        comuna="Villarrica",
    )


@respx.mock
def test_reverse_solo_town_sin_calle() -> None:
    payload = {
        "display_name": "Pucón, Región de La Araucanía, Chile",
        "address": {
            "town": "Pucón",
        },
    }
    respx.get(URL_REVERSE).mock(return_value=httpx.Response(200, json=payload))

    lugar = direccion_desde_coordenadas(-39.28223, -71.95427)

    assert lugar == Lugar(
        lat=-39.28223,
        lng=-71.95427,
        direccion="Pucón",
        comuna="Pucón",
    )


@respx.mock
def test_reverse_respaldo_display_name() -> None:
    payload = {
        "display_name": "Parque Nacional Conguillío, Región de La Araucanía, Chile",
        "address": {
            "state": "Región de La Araucanía",
            "country": "Chile",
        },
    }
    respx.get(URL_REVERSE).mock(return_value=httpx.Response(200, json=payload))

    lugar = direccion_desde_coordenadas(-38.65, -71.65)

    assert lugar == Lugar(
        lat=-38.65,
        lng=-71.65,
        direccion="Parque Nacional Conguillío, Región de La Araucanía",
        comuna=None,
    )


@respx.mock
def test_reverse_direccion_vacia_usa_coordenadas() -> None:
    payload = {
        "display_name": "",
        "address": {},
    }
    respx.get(URL_REVERSE).mock(return_value=httpx.Response(200, json=payload))

    lugar = direccion_desde_coordenadas(-38.7359123, -72.5904)

    assert lugar == Lugar(
        lat=-38.7359123,
        lng=-72.5904,
        direccion="-38.73591, -72.59040",
        comuna=None,
    )


@respx.mock
def test_reverse_http_500_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    respx.get(URL_REVERSE).mock(return_value=httpx.Response(500, text="Internal Server Error"))

    with caplog.at_level(logging.WARNING, logger=geocodificacion.__name__):
        resultado = direccion_desde_coordenadas(-38.7359, -72.5904)

    assert resultado is None
    assert any("500" in rec.message for rec in caplog.records)


@respx.mock
def test_reverse_connect_error_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    respx.get(URL_REVERSE).mock(side_effect=httpx.ConnectError("sin conexión"))

    with caplog.at_level(logging.WARNING, logger=geocodificacion.__name__):
        resultado = direccion_desde_coordenadas(-38.7359, -72.5904)

    assert resultado is None
    assert caplog.records


@respx.mock
def test_reverse_json_con_clave_error_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    respx.get(URL_REVERSE).mock(
        return_value=httpx.Response(200, json={"error": "Unable to geocode"})
    )

    with caplog.at_level(logging.WARNING, logger=geocodificacion.__name__):
        resultado = direccion_desde_coordenadas(0.0, 0.0)

    assert resultado is None
    assert any("Unable to geocode" in rec.message for rec in caplog.records)


@respx.mock
def test_reverse_sin_campos_esperados_devuelve_none() -> None:
    respx.get(URL_REVERSE).mock(return_value=httpx.Response(200, json={"place_id": 123}))

    assert direccion_desde_coordenadas(-38.7359, -72.5904) is None


@respx.mock
def test_buscar_direccion_ok_convierte_coordenadas_y_restringe_a_chile() -> None:
    payload = [
        {
            "lat": "-38.73965",
            "lon": "-72.59842",
            "display_name": "Avenida Alemania 0675, Temuco, Región de La Araucanía, Chile",
            "address": {
                "road": "Avenida Alemania",
                "house_number": "0675",
                "city": "Temuco",
                "country": "Chile",
            },
        }
    ]
    ruta = respx.get(URL_SEARCH).mock(return_value=httpx.Response(200, json=payload))

    with httpx.Client() as cliente:
        lugar = buscar_direccion("  Av Alemania 0675, Temuco  ", http=cliente)

    assert lugar == Lugar(
        lat=-38.73965,
        lng=-72.59842,
        direccion="Avenida Alemania 0675, Temuco",
        comuna="Temuco",
    )
    assert isinstance(lugar.lat, float)
    assert isinstance(lugar.lng, float)

    assert ruta.call_count == 1
    req = ruta.calls.last.request
    params = req.url.params
    assert params["format"] == "jsonv2"
    assert params["q"] == "Av Alemania 0675, Temuco"
    assert params["countrycodes"] == "cl"
    assert params["limit"] == "1"
    assert params["addressdetails"] == "1"
    assert params["accept-language"] == "es"
    assert req.headers["user-agent"] == settings.nominatim_user_agent


@respx.mock
def test_buscar_direccion_lista_vacia_devuelve_none() -> None:
    ruta = respx.get(URL_SEARCH).mock(return_value=httpx.Response(200, json=[]))

    resultado = buscar_direccion("Calle Inexistente 99999, Temuco")

    assert resultado is None
    assert ruta.call_count == 1


@respx.mock
def test_buscar_direccion_texto_en_blanco_no_hace_solicitud() -> None:
    ruta = respx.get(URL_SEARCH).mock(return_value=httpx.Response(200, json=[]))

    assert buscar_direccion("") is None
    assert buscar_direccion("   \t\n  ") is None
    assert ruta.call_count == 0


@respx.mock
def test_buscar_direccion_error_de_red_y_coordenadas_invalidas_devuelven_none() -> None:
    respx.get(URL_SEARCH).mock(side_effect=httpx.ReadTimeout("timeout"))
    assert buscar_direccion("Temuco") is None

    respx.get(URL_SEARCH).mock(
        return_value=httpx.Response(200, json=[{"lat": "no-es-numero", "lon": "-72.5"}])
    )
    assert buscar_direccion("Temuco") is None


def test_formatear_direccion_prioridad_campos() -> None:
    assert (
        formatear_direccion({"pedestrian": "Paseo Bulnes", "municipality": "Santiago"})
        == "Paseo Bulnes, Santiago"
    )
    assert (
        formatear_direccion({"residential": "Pasaje Sur", "house_number": "45", "suburb": "Labranza"})
        == "Pasaje Sur 45, Labranza"
    )
    assert formatear_direccion({"path": "Sendero Bosque"}) == "Sendero Bosque"
    assert formatear_direccion({}, "Cerro Ñielol, Temuco, Chile") == "Cerro Ñielol, Temuco"
    assert formatear_direccion({}, "   ") == ""


@respx.mock
def test_throttle_espera_entre_llamadas_consecutivas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(geocodificacion, "INTERVALO_MIN_S", 1.0)
    monkeypatch.setattr(geocodificacion, "_ultimo_llamado_mono", None)

    reloj = {"actual": 100.0}
    esperas: list[float] = []

    def fake_monotonic() -> float:
        return reloj["actual"]

    def fake_sleep(segundos: float) -> None:
        esperas.append(segundos)
        reloj["actual"] += segundos

    monkeypatch.setattr(geocodificacion.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(geocodificacion.time, "sleep", fake_sleep)

    payload = {"address": {"city": "Temuco"}, "display_name": "Temuco, Chile"}
    ruta = respx.get(URL_REVERSE).mock(return_value=httpx.Response(200, json=payload))

    # Primera llamada: no debe esperar.
    assert direccion_desde_coordenadas(-38.73, -72.59) is not None
    assert esperas == []

    # Segunda llamada 0.25 s después: debe esperar ~0.75 s.
    reloj["actual"] += 0.25
    assert direccion_desde_coordenadas(-38.74, -72.60) is not None
    assert len(esperas) == 1
    assert esperas[0] == pytest.approx(0.75)

    # Tercera llamada 1.5 s después: ya superó el intervalo, no debe esperar.
    reloj["actual"] += 1.5
    assert direccion_desde_coordenadas(-38.75, -72.61) is not None
    assert len(esperas) == 1
    assert ruta.call_count == 3


def test_comuna_en_el_gran_santiago_es_el_suburb():
    from app.services.geocodificacion import formatear_direccion

    address = {"road": "Avenida Tajamar", "suburb": "Las Condes", "city": "Santiago",
               "county": "Provincia de Santiago"}
    assert formatear_direccion(address) == "Avenida Tajamar, Las Condes"
    # Comuna de Santiago (centro): sin suburb, queda "Santiago"
    assert formatear_direccion({"road": "Virginia Opazo", "house_number": "17", "city": "Santiago"}) == "Virginia Opazo 17, Santiago"
    # Fuera de Santiago, un suburb no reemplaza a la ciudad
    assert formatear_direccion({"road": "Manuel Rodríguez", "suburb": "Centro", "city": "Temuco"}) == "Manuel Rodríguez, Temuco"
