import json
from pathlib import Path

import httpx
import pytest
import respx

from app.ia.frames import Fotograma
from app.ia.vision import URL_MISTRAL, ErrorConfiguracion, ErrorServicioIA, ErrorVision, analizar_fotogramas, construir_payload, schema_analisis

EJEMPLOS = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
ANALISIS = json.loads((EJEMPLOS / "analisis_vision_mistral.json").read_text())
FOTOS = [Fotograma(segundo=2 * i, nitidez=100.0, jpeg=b"\xff\xd8jpeg%d" % i) for i in range(3)]


def respuesta(contenido):
    return httpx.Response(200, json={"choices": [{"message": {"content": contenido}}]})


def test_schema_sin_refs_y_estricto():
    s = schema_analisis()
    assert "$ref" not in json.dumps(s)
    assert s["additionalProperties"] is False
    assert set(s["required"]) == set(s["properties"])
    assert s["properties"]["contacto"]["enum"] == ["contacto", "cerca", "despejado"]
    assert "riesgo" not in s["properties"]  # el LLM no decide el riesgo


def test_payload_lleva_3_imagenes_y_json_schema():
    p = construir_payload(FOTOS, "modelo-x")
    imagenes = [c for c in p["messages"][1]["content"] if c["type"] == "image_url"]
    assert len(imagenes) == 3
    assert imagenes[0]["image_url"].startswith("data:image/jpeg;base64,")
    assert p["response_format"]["type"] == "json_schema"
    assert p["response_format"]["json_schema"]["strict"] is True
    assert p["temperature"] == 0


@respx.mock
def test_respuesta_valida():
    ruta = respx.post(URL_MISTRAL).mock(return_value=respuesta(json.dumps(ANALISIS)))
    a = analizar_fotogramas(FOTOS, api_key="k")
    assert a.contacto == "contacto" and a.tipo_linea == "media_tension"
    assert ruta.calls[0].request.headers["Authorization"] == "Bearer k"


@respx.mock
def test_reintenta_si_el_json_no_cumple_el_contrato():
    malo = dict(ANALISIS, contacto="toca")
    ruta = respx.post(URL_MISTRAL).mock(side_effect=[respuesta(json.dumps(malo)), respuesta(json.dumps(ANALISIS))])
    assert analizar_fotogramas(FOTOS, api_key="k").contacto == "contacto"
    assert ruta.call_count == 2


@respx.mock
def test_dos_fallos_de_servicio_lanzan_error_servicio():
    respx.post(URL_MISTRAL).mock(side_effect=[httpx.Response(500), httpx.ConnectError("sin red")])
    with pytest.raises(ErrorServicioIA):
        analizar_fotogramas(FOTOS, api_key="k")


@respx.mock
def test_rate_limit_se_reintenta():
    ruta = respx.post(URL_MISTRAL).mock(side_effect=[httpx.Response(429), respuesta(json.dumps(ANALISIS))])
    assert analizar_fotogramas(FOTOS, api_key="k").contacto == "contacto"
    assert ruta.call_count == 2


@respx.mock
def test_dos_salidas_invalidas_lanzan_error_vision():
    respx.post(URL_MISTRAL).mock(return_value=respuesta("no es json"))
    with pytest.raises(ErrorVision):
        analizar_fotogramas(FOTOS, api_key="k")


@respx.mock
@pytest.mark.parametrize("codigo", [400, 401, 402, 403, 404, 422])
def test_errores_de_configuracion_no_se_reintentan(codigo):
    cuerpo = {"message": "Out of credits", "type": "billing_wallet_depleted"}
    ruta = respx.post(URL_MISTRAL).mock(return_value=httpx.Response(codigo, json=cuerpo))
    with pytest.raises(ErrorConfiguracion, match=f"HTTP {codigo}.*Out of credits"):
        analizar_fotogramas(FOTOS, api_key="k")
    assert ruta.call_count == 1  # cada llamada cuesta: no se reintenta


@respx.mock
def test_sin_modelo_usa_el_de_settings(monkeypatch):
    monkeypatch.setattr("app.ia.vision.settings.mistral_vision_model", "modelo-de-settings")
    ruta = respx.post(URL_MISTRAL).mock(return_value=respuesta(json.dumps(ANALISIS)))
    analizar_fotogramas(FOTOS, api_key="k")
    assert json.loads(ruta.calls[0].request.content)["model"] == "modelo-de-settings"


def test_modelo_por_defecto_existe_en_mistral():
    from app.config import Settings

    # pixtral-12b-2409 fue retirado; el default debe ser un modelo multimodal vigente.
    assert Settings.model_fields["mistral_vision_model"].default == "mistral-medium-latest"


@respx.mock
def test_contenido_en_bloques():
    respx.post(URL_MISTRAL).mock(return_value=respuesta([{"type": "text", "text": json.dumps(ANALISIS)}]))
    assert analizar_fotogramas(FOTOS, api_key="k").follaje == "denso"


@respx.mock
def test_fotograma_principal_fuera_de_rango_se_corrige():
    respx.post(URL_MISTRAL).mock(return_value=respuesta(json.dumps(dict(ANALISIS, fotograma_principal=2))))
    assert analizar_fotogramas(FOTOS[:1], api_key="k").fotograma_principal == 0


def test_sin_api_key(monkeypatch):
    monkeypatch.setattr("app.ia.vision.settings.mistral_api_key", "")
    with pytest.raises(ErrorConfiguracion, match="MISTRAL_API_KEY"):
        analizar_fotogramas(FOTOS)
