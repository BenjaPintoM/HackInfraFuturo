"""DEMO=1 enganchado en visión, clima y verificación (#22). Sin red: respx y caché en tmp_path."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from app.config import settings
from app.contrato import AnalisisVision, Clima, VerificacionDespeje
from app.ia.clima import URL_OPEN_METEO, obtener_clima
from app.ia.frames import Fotograma
from app.ia.riesgo import calcular_riesgo
from app.ia.verificacion import verificar_despeje
from app.ia.vision import URL_GEMINI, Proveedor, analizar_fotogramas

CACHE_REPO = Path(__file__).resolve().parents[1] / "demo_cache"
GEMINI = Proveedor("gemini", URL_GEMINI, "k-test", "modelo-test", True)
FOTOGRAMAS = [Fotograma(jpeg=bytes([i]) * 50, segundo=float(i), nitidez=100.0) for i in range(3)]


@pytest.fixture
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """DEMO=1 con una copia de los escenarios de respaldo del repo en un directorio temporal."""
    destino = tmp_path / "demo_cache"
    shutil.copytree(CACHE_REPO, destino)
    monkeypatch.setattr(settings, "demo", True)
    monkeypatch.setattr(settings, "demo_cache_dir", str(destino))
    return destino


def _respuesta_ia(contenido: dict) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(contenido)}}]})


ANALISIS_REAL = {
    "escena_valida": True,
    "contacto": "cerca",
    "tipo_linea": "baja_tension",
    "follaje": "moderado",
    "confianza": 0.8,
    "descripcion": "Rama a medio metro del cable de baja tensión.",
    "fotograma_principal": 2,
}


def test_escenarios_por_defecto_validan_y_dan_critico():
    analisis = AnalisisVision.model_validate_json((CACHE_REPO / "vision" / "_default.json").read_text())
    clima = Clima.model_validate_json((CACHE_REPO / "clima" / "_default.json").read_text())
    VerificacionDespeje.model_validate_json((CACHE_REPO / "verificacion" / "_default.json").read_text())
    assert calcular_riesgo(analisis, clima).nivel == "critico"


def test_grabaciones_reales_de_demo_validan_y_caso_critico_da_critico():
    for archivo in (CACHE_REPO / "vision").glob("*.json"):
        AnalisisVision.model_validate_json(archivo.read_text())
    for archivo in (CACHE_REPO / "clima").glob("*.json"):
        Clima.model_validate_json(archivo.read_text())

    critico = AnalisisVision.model_validate_json((CACHE_REPO / "vision" / "8fda89d599110e81.json").read_text())
    clima_lc = Clima.model_validate_json((CACHE_REPO / "clima" / "-33.406_-70.510.json").read_text())
    assert calcular_riesgo(critico, clima_lc).nivel == "critico"


@respx.mock
def test_vision_graba_y_luego_reproduce_sin_llamar_a_la_ia(cache: Path):
    antes = {p.name for p in (cache / "vision").glob("*.json")}
    ruta = respx.post(URL_GEMINI).mock(return_value=_respuesta_ia(ANALISIS_REAL))

    primero = analizar_fotogramas(FOTOGRAMAS, proveedores=[GEMINI])
    segundo = analizar_fotogramas(FOTOGRAMAS, proveedores=[GEMINI])

    assert primero == segundo == AnalisisVision.model_validate(ANALISIS_REAL)
    assert ruta.call_count == 1
    despues = {p.name for p in (cache / "vision").glob("*.json")}
    assert len(despues - antes) == 1


@respx.mock
def test_vision_caida_usa_el_escenario_critico(cache: Path):
    respx.post(URL_GEMINI).mock(return_value=httpx.Response(503))
    analisis = analizar_fotogramas(FOTOGRAMAS[:1], proveedores=[GEMINI], intentos=1)
    assert analisis.contacto == "contacto" and analisis.tipo_linea == "media_tension"
    assert analisis.fotograma_principal == 0  # ajustado a los fotogramas disponibles


@respx.mock
def test_sin_demo_no_toca_el_disco(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "demo", False)
    monkeypatch.setattr(settings, "demo_cache_dir", str(tmp_path / "no_debe_existir"))
    respx.post(URL_GEMINI).mock(return_value=httpx.Response(503))
    with pytest.raises(Exception):
        analizar_fotogramas(FOTOGRAMAS, proveedores=[GEMINI], intentos=1)
    assert not (tmp_path / "no_debe_existir").exists()


@respx.mock
def test_clima_caido_reproduce_el_respaldo_trasladado_a_ahora(cache: Path):
    respx.get(URL_OPEN_METEO).mock(return_value=httpx.Response(503))
    ahora = datetime(2027, 3, 1, 12, 0, tzinfo=UTC)
    respaldo = Clima.model_validate_json((cache / "clima" / "_default.json").read_text())

    clima = obtener_clima(-33.4, -70.5, ahora=ahora)

    assert clima.consultado_en == ahora
    assert clima.rafaga_max_kmh == respaldo.rafaga_max_kmh
    assert clima.hora_rafaga_max - clima.consultado_en == respaldo.hora_rafaga_max - respaldo.consultado_en


@respx.mock
def test_verificacion_caida_usa_despejado(cache: Path):
    respx.post(URL_GEMINI).mock(return_value=httpx.Response(503))
    v = verificar_despeje(b"despues", b"antes", proveedores=[GEMINI], intentos=1)
    assert v.despejado and v.confianza >= 0.6


@respx.mock
def test_verificacion_graba_por_contenido_de_las_fotos(cache: Path):
    real = {"despejado": False, "confianza": 0.85, "descripcion": "Sigue una rama tocando el cable."}
    ruta = respx.post(URL_GEMINI).mock(return_value=_respuesta_ia(real))

    assert not verificar_despeje(b"D1", b"A", proveedores=[GEMINI]).despejado
    assert not verificar_despeje(b"D1", b"A", proveedores=[GEMINI]).despejado
    verificar_despeje(b"D2", b"A", proveedores=[GEMINI])  # otra foto: otra clave

    assert ruta.call_count == 2
