"""Análisis de visión con Mistral sobre los fotogramas más nítidos.

Mistral solo describe lo que ve (contrato AnalisisVision). El riesgo lo calcula
app.ia.riesgo con una fórmula determinista: aquí nunca se le pide un nivel de riesgo.
"""

from __future__ import annotations

import base64
import json
from functools import cache
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from app.config import settings
from app.contrato import AnalisisVision
from app.ia.frames import Fotograma

URL_MISTRAL = "https://api.mistral.ai/v1/chat/completions"
TIMEOUT_S = 45
_SCHEMA_PATH = Path(__file__).resolve().parents[3] / "contracts" / "contrato.schema.json"

PROMPT_SISTEMA = """\
Eres un inspector de redes eléctricas en Chile. Recibes fotogramas de un video \
grabado por un vecino o inspector municipal y debes describir SOLO lo que se ve \
sobre la vegetación y el tendido aéreo. No estimes riesgo ni recomiendes acciones.

Criterios:
- escena_valida: false si en ningún fotograma se ven a la vez vegetación y cables \
(video equivocado, muy oscuro o borroso). En ese caso usa contacto="despejado", \
tipo_linea="desconocida", follaje="ralo", confianza=0, fotograma_principal=0 y \
explica el motivo en descripcion.
- contacto: "contacto" si alguna rama toca o se apoya en un cable; "cerca" si está \
a menos de ~1 m o podría tocarlo al moverse con viento; "despejado" si hay distancia \
segura visible.
- tipo_linea: "media_tension" si hay postes altos con crucetas y aisladores y 2-3 \
conductores desnudos separados en la parte alta; "baja_tension" si son cables \
trenzados (preensamblados) o acometidas a las casas; "telecomunicaciones" si son \
cables de fibra, teléfono o TV bajo los eléctricos; "desconocida" si no se distingue. \
Si hay varios, informa el de mayor tensión con vegetación cerca.
- follaje: densidad de la vegetación junto al tendido ("denso", "moderado", "ralo").
- confianza: 0 a 1, qué tan seguro estás de "contacto".
- descripcion: una frase en español neutro, máx. 200 caracteres, concreta \
(especie si es evidente, qué toca qué).
- fotograma_principal: índice (0, 1 o 2) del fotograma que mejor muestra el problema.
Responde únicamente con el JSON pedido."""


class ErrorVision(RuntimeError):
    """Mistral respondió, pero su salida no cumple el contrato (tras el reintento): el ticket se descarta."""


class ErrorConfiguracion(RuntimeError):
    """Problema nuestro (sin key, sin saldo, modelo inexistente, payload rechazado): el ticket queda 'recibido'."""


class ErrorServicioIA(RuntimeError):
    """Mistral caído, lento o con rate limit (tras el reintento): el ticket queda 'recibido' para reintentar."""


# Estos códigos no se arreglan reintentando: 400 payload/schema rechazado, 401 key inválida,
# 402 sin saldo, 403 sin permiso, 404 modelo inexistente, 422 parámetros inválidos.
ERRORES_CONFIGURACION = {400, 401, 402, 403, 404, 422}


@cache
def schema_analisis() -> dict[str, Any]:
    """$defs.AnalisisVision del contrato con los $ref resueltos (Mistral no sigue $ref)."""
    raiz = json.loads(_SCHEMA_PATH.read_text())
    defs = raiz["$defs"]

    def resolver(nodo: Any) -> Any:
        if isinstance(nodo, dict):
            if "$ref" in nodo:
                return resolver(defs[nodo["$ref"].rsplit("/", 1)[-1]])
            return {k: resolver(v) for k, v in nodo.items()}
        if isinstance(nodo, list):
            return [resolver(v) for v in nodo]
        return nodo

    return resolver(defs["AnalisisVision"])


def _imagen(jpeg: bytes) -> dict[str, str]:
    return {"type": "image_url", "image_url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}


def construir_payload(fotogramas: list[Fotograma], modelo: str) -> dict[str, Any]:
    contenido: list[dict[str, str]] = [
        {"type": "text", "text": f"Analiza estos {len(fotogramas)} fotogramas (índices 0 a {len(fotogramas) - 1}, en orden)."}
    ]
    for i, f in enumerate(fotogramas):
        contenido.append({"type": "text", "text": f"Fotograma {i} (segundo {f.segundo:g}):"})
        contenido.append(_imagen(f.jpeg))
    return {
        "model": modelo,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": contenido},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "analisis_vision", "schema": schema_analisis(), "strict": True},
        },
    }


def _parsear(respuesta: dict[str, Any], n_fotogramas: int) -> AnalisisVision:
    texto = respuesta["choices"][0]["message"]["content"]
    if isinstance(texto, list):  # algunos modelos devuelven bloques de contenido
        texto = "".join(b.get("text", "") for b in texto)
    analisis = AnalisisVision.model_validate_json(texto)
    if analisis.fotograma_principal >= n_fotogramas:
        analisis = analisis.model_copy(update={"fotograma_principal": 0})
    return analisis


def analizar_fotogramas(
    fotogramas: list[Fotograma],
    *,
    http: httpx.Client | None = None,
    api_key: str | None = None,
    modelo: str | None = None,
    intentos: int = 2,
) -> AnalisisVision:
    """Llama a Mistral y devuelve un AnalisisVision válido.

    Reintenta 1 vez solo lo que puede arreglarse reintentando (red, 5xx, 429, salida inválida).
    """
    if not fotogramas:
        raise ErrorVision("No hay fotogramas para analizar")
    api_key = api_key or settings.mistral_api_key
    if not api_key:
        raise ErrorConfiguracion("Falta MISTRAL_API_KEY")
    payload = construir_payload(fotogramas, modelo or settings.mistral_vision_model)
    cliente = http or httpx.Client(timeout=TIMEOUT_S)
    ultimo_error: Exception | None = None
    salida_invalida = False
    try:
        for _ in range(intentos):
            try:
                r = cliente.post(URL_MISTRAL, json=payload, headers={"Authorization": f"Bearer {api_key}"})
            except httpx.HTTPError as e:  # red / timeout: transitorio
                ultimo_error, salida_invalida = e, False
                continue
            if r.status_code in ERRORES_CONFIGURACION:
                # Reintentar no sirve y cada llamada cuesta: falla de inmediato.
                raise ErrorConfiguracion(f"Mistral HTTP {r.status_code}: {_extracto(r)}")
            if r.status_code == 429 or r.status_code >= 500:
                ultimo_error, salida_invalida = ErrorServicioIA(f"Mistral HTTP {r.status_code}: {_extracto(r)}"), False
                continue
            try:
                r.raise_for_status()
                return _parsear(r.json(), len(fotogramas))
            except (httpx.HTTPError, ValidationError, KeyError, IndexError, ValueError) as e:
                ultimo_error, salida_invalida = e, True
    finally:
        if http is None:
            cliente.close()
    if salida_invalida:
        raise ErrorVision(f"Mistral devolvió una respuesta inválida {intentos} veces: {ultimo_error}") from ultimo_error
    raise ErrorServicioIA(f"Mistral no disponible tras {intentos} intentos: {ultimo_error}") from ultimo_error


def _extracto(r: httpx.Response, largo: int = 300) -> str:
    return r.text[:largo].replace("\n", " ")
