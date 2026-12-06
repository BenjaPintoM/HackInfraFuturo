"""Verificación antes/después (#14) con proveedores falsos (sin red)."""

import json

import httpx
import pytest
import respx

from app.ia.verificacion import construir_payload, parsear, verificar_despeje
from app.ia.vision import URL_GEMINI, URL_MISTRAL, ErrorConfiguracion, ErrorVision, Proveedor

ANTES = b"\xff\xd8\xffANTES"
DESPUES_PNG = b"\x89PNG\r\n\x1a\nDESPUES"
OK = {"despejado": True, "confianza": 0.9, "descripcion": "Ramas retiradas; el cable queda con más de 1 m libre"}

MISTRAL = Proveedor("mistral", URL_MISTRAL, "km", "mistral-medium-latest", False)
GEMINI = Proveedor("gemini", URL_GEMINI, "kg", "gemini-3.5-flash-lite", True)


def respuesta(contenido):
    return httpx.Response(200, json={"choices": [{"message": {"content": contenido}}]})


def test_payload_lleva_antes_y_despues_con_su_formato():
    p = construir_payload(DESPUES_PNG, ANTES, "m")
    imagenes = [c["image_url"] for c in p["messages"][1]["content"] if c["type"] == "image_url"]
    assert imagenes[0].startswith("data:image/jpeg;base64,") and imagenes[1].startswith("data:image/png;base64,")
    esquema = p["response_format"]["json_schema"]
    assert esquema["strict"] is True and set(esquema["schema"]["required"]) == {"despejado", "confianza", "descripcion"}
    assert esquema["schema"]["additionalProperties"] is False


def test_payload_sin_foto_del_antes():
    p = construir_payload(DESPUES_PNG, None, "m", imagen_como_objeto=True)
    contenido = p["messages"][1]["content"]
    assert sum(c["type"] == "image_url" for c in contenido) == 1
    assert contenido[-1]["image_url"]["url"].startswith("data:image/png")  # formato objeto (Gemini)
    assert "No hay foto del antes" in contenido[0]["text"]


def test_parsear_recorta_descripciones_largas():
    v = parsear({"choices": [{"message": {"content": json.dumps(dict(OK, descripcion="x" * 500))}}]})
    assert len(v.descripcion) == 200 and v.despejado


@respx.mock
def test_verifica_con_el_primer_proveedor():
    ruta = respx.post(URL_MISTRAL).mock(return_value=respuesta(json.dumps(OK)))
    v = verificar_despeje(DESPUES_PNG, ANTES, proveedores=[MISTRAL, GEMINI])
    assert v.despejado and v.confianza == 0.9
    assert ruta.calls[0].request.headers["Authorization"] == "Bearer km"


@respx.mock
def test_sin_saldo_en_mistral_usa_gemini():
    respx.post(URL_MISTRAL).mock(return_value=httpx.Response(402, json={"message": "Out of credits"}))
    respx.post(URL_GEMINI).mock(return_value=respuesta(json.dumps(dict(OK, despejado=False, confianza=0.8))))
    v = verificar_despeje(DESPUES_PNG, ANTES, proveedores=[MISTRAL, GEMINI])
    assert v.despejado is False


@respx.mock
def test_salida_invalida_en_todos_es_error_vision():
    respx.post(URL_GEMINI).mock(return_value=respuesta('{"despejado": "quizás"}'))
    with pytest.raises(ErrorVision):
        verificar_despeje(DESPUES_PNG, ANTES, proveedores=[GEMINI])


@respx.mock
def test_sin_saldo_en_todos_es_error_configuracion():
    respx.post(URL_MISTRAL).mock(return_value=httpx.Response(402))
    with pytest.raises(ErrorConfiguracion):
        verificar_despeje(DESPUES_PNG, ANTES, proveedores=[MISTRAL])


def test_sin_foto_del_despues():
    with pytest.raises(ErrorVision):
        verificar_despeje(b"", ANTES, proveedores=[GEMINI])
