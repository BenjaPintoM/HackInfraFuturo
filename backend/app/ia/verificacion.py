"""Verificación de la foto del después (#14): compara antes vs. después con el modelo de visión.

Usa la misma cascada de proveedores que el análisis del video (VISION_PROVIDERS) y el JSON
Schema estricto del contrato (VerificacionDespeje). El modelo solo describe si el tramo quedó
despejado; la decisión de cerrar (umbral de confianza) la toma app.services.cierre.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.contrato import VerificacionDespeje
from app.ia import demo
from app.ia.vision import ErrorVision, Proveedor, _imagen, en_cascada, schema_contrato

MAX_DESCRIPCION = 200

PROMPT_SISTEMA = """\
Eres un inspector de redes eléctricas en Chile que verifica trabajos de poda. Recibes la \
foto del ANTES (el reporte del vecino: vegetación cerca o sobre el tendido) y la foto del \
DESPUÉS (tomada por la cuadrilla al terminar). Debes decidir si el tendido quedó despejado.

Criterios:
- despejado: true SOLO si en la foto del después se ve el tendido (cables) y ninguna rama \
lo toca ni queda a menos de ~1 m. Si aún hay ramas sobre o muy cerca del cable, false.
- Si la foto del después no muestra cables, está muy oscura o borrosa, o claramente es otro \
lugar distinto al de la foto del antes, usa despejado=false con confianza baja (≤ 0.3) y \
explica el motivo.
- Si no hay foto del antes, evalúa solo la del después con los mismos criterios.
- confianza: 0 a 1, qué tan seguro estás de "despejado".
- descripcion: una frase en español neutro, máx. 200 caracteres, concreta (qué cambió, qué \
distancia queda, o por qué no se puede confirmar).
No estimes riesgo ni recomiendes acciones. Responde únicamente con el JSON pedido."""


def _mime(imagen: bytes) -> str:
    if imagen.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(imagen) >= 12 and imagen[:4] == b"RIFF" and imagen[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def construir_payload(
    foto_despues: bytes, foto_antes: bytes | None, modelo: str, *, imagen_como_objeto: bool = False
) -> dict[str, Any]:
    contenido: list[dict[str, Any]] = []
    if foto_antes is not None:
        contenido += [
            {"type": "text", "text": "Foto del ANTES (reporte del vecino):"},
            _imagen(foto_antes, imagen_como_objeto, _mime(foto_antes)),
        ]
    else:
        contenido.append({"type": "text", "text": "No hay foto del antes; evalúa solo la del después."})
    contenido += [
        {"type": "text", "text": "Foto del DESPUÉS (cuadrilla, al terminar la poda):"},
        _imagen(foto_despues, imagen_como_objeto, _mime(foto_despues)),
    ]
    return {
        "model": modelo,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": contenido},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "verificacion_despeje",
                "schema": schema_contrato("VerificacionDespeje"),
                "strict": True,
            },
        },
    }


def parsear(respuesta: dict[str, Any]) -> VerificacionDespeje:
    texto = respuesta["choices"][0]["message"]["content"]
    if isinstance(texto, list):  # algunos modelos devuelven bloques de contenido
        texto = "".join(b.get("text", "") for b in texto)
    datos = json.loads(texto)
    if isinstance(datos, dict) and isinstance(datos.get("descripcion"), str):
        # Algunos proveedores no respetan maxLength; recortar no cambia el veredicto.
        datos["descripcion"] = datos["descripcion"].strip()[:MAX_DESCRIPCION]
    return VerificacionDespeje.model_validate(datos)


def verificar_despeje(
    foto_despues: bytes,
    foto_antes: bytes | None = None,
    *,
    http: httpx.Client | None = None,
    proveedores: list[Proveedor] | None = None,
    intentos: int = 2,
) -> VerificacionDespeje:
    """Compara antes/después. Lanza ErrorVision / ErrorConfiguracion / ErrorServicioIA si falla.

    Con DEMO=1 se graba y reproduce por contenido de las fotos (app.ia.demo).
    """
    if not foto_despues:
        raise ErrorVision("No hay foto del después para verificar")
    return demo.con_cache(
        "verificacion",
        demo.clave_bytes(foto_despues, foto_antes or b""),
        lambda: _verificar_real(foto_despues, foto_antes, http=http, proveedores=proveedores, intentos=intentos),
        VerificacionDespeje,
    )


def _verificar_real(
    foto_despues: bytes,
    foto_antes: bytes | None,
    *,
    http: httpx.Client | None,
    proveedores: list[Proveedor] | None,
    intentos: int,
) -> VerificacionDespeje:
    return en_cascada(
        lambda prov: construir_payload(
            foto_despues, foto_antes, prov.modelo, imagen_como_objeto=prov.imagen_como_objeto
        ),
        parsear,
        http=http,
        proveedores=proveedores,
        intentos=intentos,
    )

