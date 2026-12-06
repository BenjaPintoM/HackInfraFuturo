"""Redacción del resumen del oficio con IA (#15). Sin red: Gemini se simula con respx."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from app.config import settings
from app.contrato import Ticket
from app.ia import redaccion
from app.ia.redaccion import (
    LARGO_MAX,
    hechos_ticket,
    parsear,
    proveedores_texto,
    redactar_resumen,
    resumen_respaldo,
)
from app.ia.vision import URL_GEMINI, ErrorConfiguracion, ErrorVision, Proveedor

EJEMPLOS = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
GEMINI = Proveedor("gemini", URL_GEMINI, "k-test", "gemini-texto-test", True)
RESUMEN = (
    "Mediante reporte ciudadano se constató vegetación en contacto con una línea de media tensión. "
    "Atendido el pronóstico de ráfagas, el riesgo se calificó como crítico y se ejecutó la poda, "
    "cuyo resultado se verificó con la fotografía posterior."
)


def _ticket_cerrado(**cambios) -> Ticket:
    raw = json.loads((EJEMPLOS / "ticket_critico.json").read_text(encoding="utf-8"))
    raw.update({"estado": "cerrado", "empresa_id": 1}, **cambios)
    return Ticket.model_validate(raw)


def _respuesta(texto) -> dict:
    return {"choices": [{"message": {"content": texto}}]}


def test_hechos_sin_telefono_ni_urls():
    t = _ticket_cerrado()
    volcado = json.dumps(hechos_ticket(t), ensure_ascii=False)
    assert t.reporter_phone not in volcado
    assert t.reporter_phone[-4:] not in volcado
    assert "http" not in volcado
    assert t.direccion in volcado
    assert "fecha_cierre" in volcado


def test_hechos_tolera_ticket_sin_analisis_ni_clima():
    t = _ticket_cerrado(analisis=None, clima=None, riesgo_detalle=None, jurisdiccion=None, direccion=None)
    hechos = hechos_ticket(t)
    assert "analisis_imagen" not in hechos and "pronostico_72h" not in hechos and "riesgo" not in hechos


def test_parsear_limpia_markdown_y_espacios():
    assert parsear(_respuesta(f"**Resumen:**\n\n {RESUMEN}  ")) == f"Resumen: {RESUMEN}"


def test_parsear_acepta_bloques_de_contenido():
    assert parsear(_respuesta([{"type": "text", "text": RESUMEN}])) == RESUMEN


def test_parsear_rechaza_texto_corto():
    with pytest.raises(ValueError):
        parsear(_respuesta("Listo."))


def test_parsear_recorta_en_una_oracion():
    largo = " ".join([RESUMEN] * 6)
    texto = parsear(_respuesta(largo))
    assert len(texto) <= LARGO_MAX
    assert texto.endswith(".")


def test_proveedores_texto_usa_modelo_de_texto(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "vision_providers", "mistral,gemini")
    monkeypatch.setattr(settings, "gemini_text_model", "g-texto")
    monkeypatch.setattr(settings, "mistral_text_model", "m-texto")
    assert [(p.nombre, p.modelo) for p in proveedores_texto()] == [("mistral", "m-texto"), ("gemini", "g-texto")]


@respx.mock
def test_redactar_resumen_llama_a_gemini_con_los_hechos():
    ruta = respx.post(URL_GEMINI).mock(return_value=httpx.Response(200, json=_respuesta(RESUMEN)))
    t = _ticket_cerrado()

    assert redactar_resumen(t, proveedores=[GEMINI]) == RESUMEN

    enviado = json.loads(ruta.calls.last.request.content)
    assert enviado["model"] == "gemini-texto-test"
    assert ruta.calls.last.request.headers["authorization"] == "Bearer k-test"
    usuario = enviado["messages"][1]["content"]
    assert t.direccion in usuario and t.reporter_phone not in usuario


@respx.mock
def test_redactar_resumen_salida_invalida_lanza_error_vision():
    respx.post(URL_GEMINI).mock(return_value=httpx.Response(200, json=_respuesta("ok")))
    with pytest.raises(ErrorVision):
        redactar_resumen(_ticket_cerrado(), proveedores=[GEMINI])


@respx.mock
def test_redactar_resumen_sin_saldo_lanza_error_configuracion():
    ruta = respx.post(URL_GEMINI).mock(return_value=httpx.Response(402, json={"error": "sin saldo"}))
    with pytest.raises(ErrorConfiguracion):
        redactar_resumen(_ticket_cerrado(), proveedores=[GEMINI])
    assert ruta.call_count == 1  # no reintenta lo que no se arregla reintentando


def test_resumen_respaldo_completo():
    t = _ticket_cerrado()
    texto = resumen_respaldo(t)
    assert f"Ticket #{t.id}" in texto
    assert t.direccion in texto
    assert "se verificó con la fotografía posterior" in texto
    assert t.reporter_phone not in texto
    assert "crítico" in texto or "medio" in texto or "bajo" in texto


def test_resumen_respaldo_minimo_sin_datos():
    texto = resumen_respaldo(_ticket_cerrado(analisis=None, clima=None, riesgo_detalle=None, direccion=None))
    assert "coordenadas" in texto
    assert len(texto) >= redaccion.LARGO_MIN // 2
