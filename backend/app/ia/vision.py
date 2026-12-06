"""Análisis de visión sobre los fotogramas más nítidos, con proveedores en cascada.

El modelo solo describe lo que ve (contrato AnalisisVision). El riesgo lo calcula
app.ia.riesgo con una fórmula determinista: aquí nunca se le pide un nivel de riesgo.

Proveedores (VISION_PROVIDERS, en orden de preferencia; por defecto solo "gemini"):
- gemini: endpoint compatible con OpenAI de la Gemini API (principal).
- mistral: API propia de Mistral (opcional, p. ej. VISION_PROVIDERS=mistral,gemini).
Ambos reciben el mismo prompt y el mismo JSON Schema estricto del contrato. Si uno
falla se intenta el siguiente; ver analizar_fotogramas para cómo se combinan los errores.
"""

from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from collections.abc import Callable
from typing import Any, TypeVar

import httpx
from pydantic import ValidationError

from app.config import settings
from app.contrato import AnalisisVision
from app.ia.frames import Fotograma
from app.ia import demo

log = logging.getLogger(__name__)

T = TypeVar("T")

URL_MISTRAL = "https://api.mistral.ai/v1/chat/completions"
URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
TIMEOUT_S = 20  # por intento; con respaldo disponible no se reintenta (ver analizar_fotogramas)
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
    """Todos los proveedores respondieron, pero con salidas que no cumplen el contrato: el ticket se descarta."""


class ErrorConfiguracion(RuntimeError):
    """Problema nuestro (sin key, sin saldo, modelo inexistente, payload rechazado): el ticket queda 'recibido'."""


class ErrorServicioIA(RuntimeError):
    """Proveedor caído, lento o con rate limit (tras el reintento): el ticket queda 'recibido' para reintentar."""


# Estos códigos no se arreglan reintentando: 400 payload/schema rechazado, 401 key inválida,
# 402 sin saldo, 403 sin permiso, 404 modelo inexistente, 422 parámetros inválidos.
ERRORES_CONFIGURACION = {400, 401, 402, 403, 404, 422}
# Estos sí pueden resolverse reintentando: 408 timeout del servidor, 429 rate limit (más los 5xx).
ERRORES_TRANSITORIOS = {408, 429}


def schema_analisis() -> dict[str, Any]:
    """$defs.AnalisisVision del contrato con los $ref resueltos (los proveedores no siguen $ref)."""
    return schema_contrato("AnalisisVision")


@cache
def schema_contrato(nombre: str) -> dict[str, Any]:
    """Un $def del contrato con los $ref resueltos, listo para response_format json_schema."""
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

    return resolver(defs[nombre])


@dataclass(frozen=True)
class Proveedor:
    nombre: str
    url: str
    api_key: str
    modelo: str
    imagen_como_objeto: bool  # OpenAI/Gemini: {"url": ...}; Mistral: la data URL como string


def proveedores_configurados() -> list[Proveedor]:
    """Proveedores en el orden de VISION_PROVIDERS, con sus keys y modelos de settings."""
    disponibles = {
        "mistral": Proveedor("mistral", URL_MISTRAL, settings.mistral_api_key, settings.mistral_vision_model, False),
        "gemini": Proveedor("gemini", URL_GEMINI, settings.gemini_api_key, settings.gemini_vision_model, True),
    }
    nombres = [n.strip().lower() for n in settings.vision_providers.split(",") if n.strip()]
    desconocidos = [n for n in nombres if n not in disponibles]
    if desconocidos or not nombres:
        raise ErrorConfiguracion(
            f"VISION_PROVIDERS inválido: {settings.vision_providers!r} (opciones: {', '.join(disponibles)})"
        )
    return [disponibles[n] for n in nombres]


def _imagen(jpeg: bytes, como_objeto: bool = False, mime: str = "image/jpeg") -> dict[str, Any]:
    url = f"data:{mime};base64," + base64.b64encode(jpeg).decode()
    return {"type": "image_url", "image_url": {"url": url} if como_objeto else url}


def construir_payload(fotogramas: list[Fotograma], modelo: str, *, imagen_como_objeto: bool = False) -> dict[str, Any]:
    contenido: list[dict[str, Any]] = [
        {"type": "text", "text": f"Analiza estos {len(fotogramas)} fotogramas (índices 0 a {len(fotogramas) - 1}, en orden)."}
    ]
    for i, f in enumerate(fotogramas):
        contenido.append({"type": "text", "text": f"Fotograma {i} (segundo {f.segundo:g}):"})
        contenido.append(_imagen(f.jpeg, imagen_como_objeto))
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


def _llamar(
    prov: Proveedor,
    construir: Callable[[Proveedor], dict[str, Any]],
    parsear: Callable[[dict[str, Any]], T],
    cliente: httpx.Client,
    intentos: int,
) -> T:
    """Un proveedor, con 1 reintento solo para lo que puede arreglarse reintentando."""
    if not prov.api_key:
        raise ErrorConfiguracion(f"{prov.nombre}: falta la API key")
    payload = construir(prov)
    headers = {"Authorization": f"Bearer {prov.api_key}"}
    ultimo_error: Exception | None = None
    salida_invalida = False
    for _ in range(intentos):
        try:
            r = cliente.post(prov.url, json=payload, headers=headers)
        except httpx.HTTPError as e:  # red / timeout: transitorio
            ultimo_error, salida_invalida = e, False
            continue
        if r.status_code in ERRORES_CONFIGURACION:
            # Reintentar no sirve y cada llamada cuesta: falla de inmediato.
            raise ErrorConfiguracion(f"{prov.nombre} HTTP {r.status_code}: {_extracto(r)}")
        if r.status_code in ERRORES_TRANSITORIOS or r.status_code >= 500:
            ultimo_error = ErrorServicioIA(f"{prov.nombre} HTTP {r.status_code}: {_extracto(r)}")
            salida_invalida = False
            continue
        if not r.is_success:
            # Cualquier otro 4xx (p. ej. 413 payload muy grande) es problema del pedido, no del video.
            raise ErrorConfiguracion(f"{prov.nombre} HTTP {r.status_code}: {_extracto(r)}")
        # Desde aquí el HTTP fue exitoso: solo un JSON fuera de contrato cuenta como salida inválida.
        try:
            return parsear(r.json())
        except (ValidationError, KeyError, IndexError, ValueError) as e:
            ultimo_error, salida_invalida = e, True
    if salida_invalida:
        raise ErrorVision(f"{prov.nombre} devolvió una respuesta inválida {intentos} veces: {ultimo_error}") from ultimo_error
    raise ErrorServicioIA(f"{prov.nombre} no disponible tras {intentos} intentos: {ultimo_error}") from ultimo_error


def analizar_fotogramas(
    fotogramas: list[Fotograma],
    *,
    http: httpx.Client | None = None,
    proveedores: list[Proveedor] | None = None,
    intentos: int = 2,
) -> AnalisisVision:
    """Devuelve el AnalisisVision del primer proveedor que responda bien (ver en_cascada).

    Con DEMO=1 se graba y reproduce por contenido de los fotogramas (app.ia.demo).
    """
    if not fotogramas:
        raise ErrorVision("No hay fotogramas para analizar")
    analisis = demo.con_cache(
        "vision",
        demo.clave_bytes(*(f.jpeg for f in fotogramas)),
        lambda: _analizar_fotogramas_real(fotogramas, http=http, proveedores=proveedores, intentos=intentos),
        AnalisisVision,
    )
    if analisis.fotograma_principal >= len(fotogramas):  # el escenario por defecto no conoce el video
        analisis = analisis.model_copy(update={"fotograma_principal": 0})
    return analisis


def _analizar_fotogramas_real(
    fotogramas: list[Fotograma],
    *,
    http: httpx.Client | None,
    proveedores: list[Proveedor] | None,
    intentos: int,
) -> AnalisisVision:
    return en_cascada(
        lambda prov: construir_payload(fotogramas, prov.modelo, imagen_como_objeto=prov.imagen_como_objeto),
        lambda respuesta: _parsear(respuesta, len(fotogramas)),
        http=http,
        proveedores=proveedores,
        intentos=intentos,
    )


def en_cascada(
    construir: Callable[[Proveedor], dict[str, Any]],
    parsear: Callable[[dict[str, Any]], T],
    *,
    http: httpx.Client | None = None,
    proveedores: list[Proveedor] | None = None,
    intentos: int = 2,
) -> T:
    """Prueba los proveedores en orden y devuelve la primera respuesta que cumpla el contrato.

    Solo el último proveedor reintenta: si hay un respaldo, ante cualquier falla se pasa al
    siguiente de inmediato (así un Mistral colgado cuesta como máximo TIMEOUT_S, no el doble).

    Si todos fallan, la excepción final decide qué pasa con el ticket:
    - ErrorVision solo si TODOS devolvieron salidas inválidas (la imagen es el problema).
    - ErrorServicioIA si alguno estaba caído o limitado (reintentable).
    - ErrorConfiguracion en el resto (keys, saldo, modelos).
    """
    proveedores = proveedores if proveedores is not None else proveedores_configurados()
    cliente = http or httpx.Client(timeout=TIMEOUT_S)
    errores: list[Exception] = []
    try:
        for i, prov in enumerate(proveedores):
            es_ultimo = i == len(proveedores) - 1
            try:
                resultado = _llamar(prov, construir, parsear, cliente, intentos if es_ultimo else 1)
            except (ErrorConfiguracion, ErrorServicioIA, ErrorVision) as e:
                siguiente = "" if es_ultimo else "; probando el siguiente proveedor"
                log.warning("Visión: %s falló (%s)%s", prov.nombre, e, siguiente)
                errores.append(e)
                continue
            if errores:
                log.info("Visión resuelta con el respaldo %s (%s)", prov.nombre, prov.modelo)
            return resultado
    finally:
        if http is None:
            cliente.close()

    detalle = " | ".join(str(e) for e in errores)
    if errores and all(isinstance(e, ErrorVision) for e in errores):
        raise ErrorVision(detalle)
    if any(isinstance(e, ErrorServicioIA) for e in errores):
        raise ErrorServicioIA(detalle)
    raise ErrorConfiguracion(detalle or "No hay proveedores de visión configurados")


def _extracto(r: httpx.Response, largo: int = 300) -> str:
    return r.text[:largo].replace("\n", " ")
