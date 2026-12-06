import json
from pathlib import Path

import httpx
import pytest
import respx

from app.ia.frames import Fotograma
from app.ia.vision import (
    URL_GEMINI,
    URL_MISTRAL,
    ErrorConfiguracion,
    ErrorServicioIA,
    ErrorVision,
    Proveedor,
    analizar_fotogramas,
    construir_payload,
    proveedores_configurados,
    schema_analisis,
)

EJEMPLOS = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
ANALISIS = json.loads((EJEMPLOS / "analisis_vision_mistral.json").read_text())
FOTOS = [Fotograma(segundo=2 * i, nitidez=100.0, jpeg=b"\xff\xd8jpeg%d" % i) for i in range(3)]

MISTRAL = Proveedor("mistral", URL_MISTRAL, "k-mistral", "mistral-medium-latest", False)
GEMINI = Proveedor("gemini", URL_GEMINI, "k-gemini", "gemini-3.5-flash-lite", True)
SIN_SALDO = httpx.Response(402, json={"message": "Out of credits", "type": "billing_wallet_depleted"})


def respuesta(contenido):
    return httpx.Response(200, json={"choices": [{"message": {"content": contenido}}]})


def ok():
    return respuesta(json.dumps(ANALISIS))


def analizar(*proveedores, fotos=FOTOS):
    return analizar_fotogramas(fotos, proveedores=list(proveedores))


# --- Payload ----------------------------------------------------------------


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
    assert imagenes[0]["image_url"].startswith("data:image/jpeg;base64,")  # formato Mistral
    assert p["response_format"]["type"] == "json_schema"
    assert p["response_format"]["json_schema"]["strict"] is True
    assert p["temperature"] == 0


def test_payload_formato_openai_para_gemini():
    p = construir_payload(FOTOS, "modelo-x", imagen_como_objeto=True)
    imagen = next(c for c in p["messages"][1]["content"] if c["type"] == "image_url")
    assert imagen["image_url"]["url"].startswith("data:image/jpeg;base64,")


# --- Un proveedor -------------------------------------------------------------


@respx.mock
def test_respuesta_valida():
    ruta = respx.post(URL_MISTRAL).mock(return_value=ok())
    a = analizar(MISTRAL)
    assert a.contacto == "contacto" and a.tipo_linea == "media_tension"
    pedido = ruta.calls[0].request
    assert pedido.headers["Authorization"] == "Bearer k-mistral"
    assert json.loads(pedido.content)["model"] == "mistral-medium-latest"


@respx.mock
def test_reintenta_si_el_json_no_cumple_el_contrato():
    malo = dict(ANALISIS, contacto="toca")
    ruta = respx.post(URL_MISTRAL).mock(side_effect=[respuesta(json.dumps(malo)), ok()])
    assert analizar(MISTRAL).contacto == "contacto"
    assert ruta.call_count == 2


@respx.mock
def test_dos_fallos_de_servicio_lanzan_error_servicio():
    respx.post(URL_MISTRAL).mock(side_effect=[httpx.Response(500), httpx.ConnectError("sin red")])
    with pytest.raises(ErrorServicioIA):
        analizar(MISTRAL)


@respx.mock
def test_rate_limit_se_reintenta():
    ruta = respx.post(URL_MISTRAL).mock(side_effect=[httpx.Response(429), ok()])
    assert analizar(MISTRAL).contacto == "contacto"
    assert ruta.call_count == 2


@respx.mock
def test_dos_salidas_invalidas_lanzan_error_vision():
    respx.post(URL_MISTRAL).mock(return_value=respuesta("no es json"))
    with pytest.raises(ErrorVision):
        analizar(MISTRAL)


@respx.mock
@pytest.mark.parametrize("codigo", [400, 401, 402, 403, 404, 422])
def test_errores_de_configuracion_no_se_reintentan(codigo):
    ruta = respx.post(URL_MISTRAL).mock(return_value=httpx.Response(codigo, json={"message": "Out of credits"}))
    with pytest.raises(ErrorConfiguracion, match=f"mistral HTTP {codigo}.*Out of credits"):
        analizar(MISTRAL)
    assert ruta.call_count == 1  # cada llamada cuesta: no se reintenta


@respx.mock
def test_408_es_transitorio_y_se_reintenta():
    ruta = respx.post(URL_MISTRAL).mock(side_effect=[httpx.Response(408), ok()])
    assert analizar(MISTRAL).contacto == "contacto"
    assert ruta.call_count == 2


@respx.mock
@pytest.mark.parametrize("codigo", [405, 409, 413, 415])
def test_otros_4xx_no_culpan_al_video(codigo):
    # Antes caían en el except de parseo y terminaban como ErrorVision (ticket descartado).
    ruta = respx.post(URL_MISTRAL).mock(return_value=httpx.Response(codigo, text="payload rechazado"))
    with pytest.raises(ErrorConfiguracion, match=f"HTTP {codigo}"):
        analizar(MISTRAL)
    assert ruta.call_count == 1


@respx.mock
def test_contenido_en_bloques():
    respx.post(URL_MISTRAL).mock(return_value=respuesta([{"type": "text", "text": json.dumps(ANALISIS)}]))
    assert analizar(MISTRAL).follaje == "denso"


@respx.mock
def test_fotograma_principal_fuera_de_rango_se_corrige():
    respx.post(URL_MISTRAL).mock(return_value=respuesta(json.dumps(dict(ANALISIS, fotograma_principal=2))))
    assert analizar(MISTRAL, fotos=FOTOS[:1]).fotograma_principal == 0


def test_proveedor_sin_api_key():
    with pytest.raises(ErrorConfiguracion, match="mistral: falta la API key"):
        analizar(Proveedor("mistral", URL_MISTRAL, "", "m", False))


# --- Cascada Mistral → Gemini ------------------------------------------------


@respx.mock
def test_mistral_sin_saldo_cae_a_gemini():
    m = respx.post(URL_MISTRAL).mock(return_value=SIN_SALDO)
    g = respx.post(URL_GEMINI).mock(return_value=ok())
    assert analizar(MISTRAL, GEMINI).contacto == "contacto"
    assert m.call_count == 1 and g.call_count == 1
    pedido = json.loads(g.calls[0].request.content)
    assert g.calls[0].request.headers["Authorization"] == "Bearer k-gemini"
    assert pedido["model"] == "gemini-3.5-flash-lite"
    assert isinstance(next(c for c in pedido["messages"][1]["content"] if c["type"] == "image_url")["image_url"], dict)


@respx.mock
def test_si_mistral_responde_no_se_llama_a_gemini():
    respx.post(URL_MISTRAL).mock(return_value=ok())
    g = respx.post(URL_GEMINI).mock(return_value=ok())
    analizar(MISTRAL, GEMINI)
    assert g.call_count == 0


@respx.mock
def test_mistral_caido_cae_a_gemini_sin_reintentar():
    m = respx.post(URL_MISTRAL).mock(return_value=httpx.Response(503))
    respx.post(URL_GEMINI).mock(return_value=ok())
    assert analizar(MISTRAL, GEMINI).tipo_linea == "media_tension"
    assert m.call_count == 1  # con respaldo disponible no se espera un segundo intento


@respx.mock
def test_mistral_colgado_cae_a_gemini_tras_un_solo_timeout():
    m = respx.post(URL_MISTRAL).mock(side_effect=httpx.ReadTimeout("colgado"))
    respx.post(URL_GEMINI).mock(return_value=ok())
    assert analizar(MISTRAL, GEMINI).contacto == "contacto"
    assert m.call_count == 1


@respx.mock
def test_el_ultimo_proveedor_si_reintenta():
    respx.post(URL_MISTRAL).mock(return_value=SIN_SALDO)
    g = respx.post(URL_GEMINI).mock(side_effect=[httpx.Response(503), ok()])
    assert analizar(MISTRAL, GEMINI).contacto == "contacto"
    assert g.call_count == 2


def test_timeout_por_intento_acotado_para_la_demo():
    from app.ia.vision import TIMEOUT_S

    assert TIMEOUT_S <= 20


def test_log_no_anuncia_siguiente_proveedor_si_era_el_ultimo(caplog):
    with respx.mock:
        respx.post(URL_MISTRAL).mock(return_value=SIN_SALDO)
        respx.post(URL_GEMINI).mock(return_value=SIN_SALDO)
        with pytest.raises(ErrorConfiguracion):
            analizar(MISTRAL, GEMINI)
    avisos = [r.getMessage() for r in caplog.records if "falló" in r.getMessage()]
    assert "siguiente proveedor" in avisos[0]
    assert "siguiente proveedor" not in avisos[1]


@respx.mock
def test_todos_sin_saldo_es_error_de_configuracion():
    respx.post(URL_MISTRAL).mock(return_value=SIN_SALDO)
    respx.post(URL_GEMINI).mock(return_value=httpx.Response(403, json={"error": "API key not valid"}))
    with pytest.raises(ErrorConfiguracion, match="mistral HTTP 402.*gemini HTTP 403"):
        analizar(MISTRAL, GEMINI)


@respx.mock
def test_si_alguno_estaba_caido_es_reintentable():
    respx.post(URL_MISTRAL).mock(return_value=SIN_SALDO)
    respx.post(URL_GEMINI).mock(return_value=httpx.Response(503))
    with pytest.raises(ErrorServicioIA):
        analizar(MISTRAL, GEMINI)


@respx.mock
def test_solo_se_descarta_si_todos_devolvieron_salida_invalida():
    respx.post(URL_MISTRAL).mock(return_value=respuesta("no es json"))
    respx.post(URL_GEMINI).mock(return_value=respuesta("{}"))
    with pytest.raises(ErrorVision):
        analizar(MISTRAL, GEMINI)


@respx.mock
def test_salida_invalida_y_sin_saldo_no_descarta():
    # Si un proveedor no pudo opinar por un problema nuestro, no culpamos al video.
    respx.post(URL_MISTRAL).mock(return_value=respuesta("no es json"))
    respx.post(URL_GEMINI).mock(return_value=SIN_SALDO)
    with pytest.raises(ErrorConfiguracion):
        analizar(MISTRAL, GEMINI)


# --- Configuración -------------------------------------------------------------


def test_por_defecto_mistral_es_principal_y_gemini_respaldo(monkeypatch):
    from app.config import Settings

    assert Settings.model_fields["vision_providers"].default == "mistral,gemini"
    assert Settings.model_fields["mistral_vision_model"].default == "mistral-medium-latest"
    monkeypatch.setattr("app.ia.vision.settings.vision_providers", "mistral,gemini")
    assert [p.nombre for p in proveedores_configurados()] == ["mistral", "gemini"]


def test_orden_configurable(monkeypatch):
    monkeypatch.setattr("app.ia.vision.settings.vision_providers", " Gemini ")
    assert [p.nombre for p in proveedores_configurados()] == ["gemini"]


@pytest.mark.parametrize("valor", ["", "openai", "mistral,claude"])
def test_vision_providers_invalido(monkeypatch, valor):
    monkeypatch.setattr("app.ia.vision.settings.vision_providers", valor)
    with pytest.raises(ErrorConfiguracion, match="VISION_PROVIDERS"):
        proveedores_configurados()
