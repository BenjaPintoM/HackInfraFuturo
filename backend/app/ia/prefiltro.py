"""Filtro previo de imágenes: descarta fotos inadecuadas antes de analizarlas o publicarlas.

Corre en dos etapas, de la más barata a la más cara:

1. Calidad (local, OpenCV, sin red): resolución mínima, imagen muy oscura, quemada,
   uniforme (lente tapado) o borrosa. Se aplica a cada fotograma del video del vecino
   y a la foto del después de la cuadrilla.
2. Contenido (modelo de visión, misma cascada que el análisis): rechaza contenido
   sensible (desnudez, violencia, contenido sexual u ofensivo), lo que no es una foto
   real (capturas de pantalla, memes, dibujos, documentos) y lo que claramente no tiene
   relación con árboles ni tendido eléctrico.

Así nada inadecuado llega a Storage ni a las páginas públicas del ticket, y no se gasta
el análisis completo en material inservible. Si el proveedor de visión falla, la etapa
de contenido no bloquea (el análisis principal igual valida la escena): una falla
nuestra nunca le cuesta el reporte al vecino.
"""

from __future__ import annotations

import json
import logging
from collections import Counter
from dataclasses import dataclass
from typing import Any, Literal

import cv2
import httpx
import numpy as np
from pydantic import BaseModel, Field

from app.ia import demo
from app.ia.vision import (
    ErrorConfiguracion,
    ErrorServicioIA,
    ErrorVision,
    Proveedor,
    _imagen,
    en_cascada,
)

log = logging.getLogger(__name__)

Medio = Literal["video", "foto"]
CodigoCalidad = Literal["ilegible", "baja_resolucion", "oscura", "sobreexpuesta", "uniforme", "borrosa"]
Categoria = Literal["apta", "contenido_sensible", "no_es_fotografia", "sin_relacion"]

# Umbrales conservadores: solo descartan imágenes claramente inservibles.
LADO_MINIMO_PX = 200
BRILLO_MINIMO = 35  # media de gris 0-255
BRILLO_MAXIMO = 230
CONTRASTE_MINIMO = 10  # desviación estándar del gris
NITIDEZ_MINIMA = 12.0  # varianza del Laplaciano medida a ANCHO_MEDICION px
ANCHO_MEDICION = 640  # se mide a un ancho fijo para que el umbral no dependa de la resolución
MAX_MOTIVO = 200

_MENSAJES_CALIDAD: dict[Medio, dict[CodigoCalidad, str]] = {
    "video": {
        "ilegible": "No pudimos abrir el video. Envíalo de nuevo desde la cámara del teléfono.",
        "baja_resolucion": "El video tiene muy baja resolución. Grábalo con la cámara del teléfono, sin reenviarlo comprimido.",
        "oscura": "El video está muy oscuro. Grábalo de día o con más luz.",
        "sobreexpuesta": "El video está quemado por el sol o a contraluz. Grábalo con el sol a tu espalda.",
        "uniforme": "No se ve nada en el video, quizá el lente estaba tapado. Grábalo apuntando a la rama y el cable.",
        "borrosa": "El video salió borroso. Grábalo con el teléfono firme y enfocando la rama y el cable.",
    },
    "foto": {
        "ilegible": "No pudimos abrir la foto. Tómala de nuevo con la cámara del teléfono.",
        "baja_resolucion": "La foto tiene muy baja resolución. Tómala con la cámara del teléfono, sin comprimirla.",
        "oscura": "La foto está muy oscura. Tómala con más luz.",
        "sobreexpuesta": "La foto está quemada por el sol o a contraluz. Tómala con el sol a tu espalda.",
        "uniforme": "No se ve nada en la foto, quizá el lente estaba tapado. Tómala apuntando al tendido.",
        "borrosa": "La foto salió borrosa. Tómala con el teléfono firme y enfocando el tendido.",
    },
}

_MENSAJES_CONTENIDO: dict[Medio, dict[Categoria, str]] = {
    "video": {
        "apta": "",
        "contenido_sensible": "El video contiene material inapropiado y no se publicará. Envía solo un video de la rama y el cable.",
        "no_es_fotografia": "Parece una captura de pantalla o una imagen editada. Graba un video real de la rama y el cable.",
        "sin_relacion": "No vemos árboles ni cables en el video. Graba la rama y el cable que la toca.",
    },
    "foto": {
        "apta": "",
        "contenido_sensible": "La foto contiene material inapropiado y no se guardará. Sube solo una foto del tendido despejado.",
        "no_es_fotografia": "Parece una captura de pantalla o una imagen editada. Sube una foto real del tendido despejado.",
        "sin_relacion": "No vemos árboles ni cables en la foto. Sube una foto del tendido despejado.",
    },
}


@dataclass(frozen=True)
class ProblemaCalidad:
    codigo: CodigoCalidad
    mensaje: str


class RevisionContenido(BaseModel):
    """Salida del modelo en la etapa de contenido (schema local, no forma parte del contrato)."""

    apta: bool
    categoria: Categoria
    motivo: str = Field(max_length=MAX_MOTIVO)

    def mensaje(self, medio: Medio) -> str:
        return _MENSAJES_CONTENIDO[medio][self.categoria]


SCHEMA_REVISION: dict[str, Any] = {
    "type": "object",
    "properties": {
        "apta": {"type": "boolean"},
        "categoria": {
            "type": "string",
            "enum": ["apta", "contenido_sensible", "no_es_fotografia", "sin_relacion"],
        },
        "motivo": {"type": "string"},
    },
    "required": ["apta", "categoria", "motivo"],
    "additionalProperties": False,
}

PROMPT_CONTENIDO = """\
Eres el filtro previo de GuardaRed, un sistema municipal chileno que recibe fotos y videos \
de ramas cerca del tendido eléctrico. Antes de analizarlas y publicarlas en páginas \
públicas, decide si las imágenes son aptas. No evalúes el riesgo ni la calidad técnica.

Categorías (elige una):
- "contenido_sensible": alguna imagen muestra desnudez, contenido sexual, violencia, \
sangre, heridos, armas apuntando, gestos o símbolos ofensivos o de odio.
- "no_es_fotografia": capturas de pantalla, memes, dibujos, imágenes con texto superpuesto \
dominante, documentos o fotos de otra pantalla.
- "sin_relacion": claramente otra cosa (selfies, interiores, comida, mascotas, vehículos \
en primer plano, objetos de cerca) sin árboles, vegetación, postes ni cables a la vista.
- "apta": fotografía real de exterior donde se ven árboles, vegetación, postes o cables, \
aunque la escena no sea perfecta. Ante la duda entre "apta" y "sin_relacion", elige "apta".

apta debe ser true solo con categoria "apta". motivo: una frase en español neutro, \
máx. 200 caracteres, que explique la decisión sin describir en detalle el contenido \
sensible. Responde únicamente con el JSON pedido."""


def _decodificar(imagen: bytes | np.ndarray) -> np.ndarray | None:
    if isinstance(imagen, np.ndarray):
        return imagen
    datos = np.frombuffer(imagen, dtype=np.uint8)
    return cv2.imdecode(datos, cv2.IMREAD_COLOR) if datos.size else None


def revisar_calidad(imagen: bytes | np.ndarray, medio: Medio = "foto") -> ProblemaCalidad | None:
    """Devuelve el primer problema de calidad encontrado, o None si la imagen sirve."""
    mensajes = _MENSAJES_CALIDAD[medio]

    def problema(codigo: CodigoCalidad) -> ProblemaCalidad:
        return ProblemaCalidad(codigo, mensajes[codigo])

    img = _decodificar(imagen)
    if img is None or img.size == 0:
        return problema("ilegible")
    alto, ancho = img.shape[:2]
    if min(alto, ancho) < LADO_MINIMO_PX:
        return problema("baja_resolucion")
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    if ancho != ANCHO_MEDICION:
        gris = cv2.resize(gris, (ANCHO_MEDICION, max(1, round(alto * ANCHO_MEDICION / ancho))), interpolation=cv2.INTER_AREA)
    brillo, contraste = (float(v[0][0]) for v in cv2.meanStdDev(gris))
    if brillo < BRILLO_MINIMO:
        return problema("oscura")
    if brillo > BRILLO_MAXIMO:
        return problema("sobreexpuesta")
    if contraste < CONTRASTE_MINIMO:
        return problema("uniforme")
    if float(cv2.Laplacian(gris, cv2.CV_64F).var()) < NITIDEZ_MINIMA:
        return problema("borrosa")
    return None


def filtrar_por_calidad(
    imagenes: list[np.ndarray], medio: Medio = "video"
) -> tuple[list[np.ndarray], ProblemaCalidad | None]:
    """Separa los fotogramas que sirven. Si ninguno sirve, devuelve el problema más frecuente."""
    aptas: list[np.ndarray] = []
    problemas: list[ProblemaCalidad] = []
    for img in imagenes:
        p = revisar_calidad(img, medio)
        if p is None:
            aptas.append(img)
        else:
            problemas.append(p)
    if aptas or not problemas:
        return aptas, None
    codigo, _ = Counter(p.codigo for p in problemas).most_common(1)[0]
    return [], next(p for p in problemas if p.codigo == codigo)


def construir_payload(
    imagenes: list[bytes], medio: Medio, modelo: str, *, imagen_como_objeto: bool = False
) -> dict[str, Any]:
    origen = "fotogramas de un video de un vecino" if medio == "video" else "foto de la cuadrilla tras la poda"
    contenido: list[dict[str, Any]] = [
        {"type": "text", "text": f"Revisa {len(imagenes)} imagen(es): {origen}."}
    ]
    for jpeg in imagenes:
        contenido.append(_imagen(jpeg, imagen_como_objeto, _mime(jpeg)))
    return {
        "model": modelo,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": PROMPT_CONTENIDO},
            {"role": "user", "content": contenido},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "revision_contenido", "schema": SCHEMA_REVISION, "strict": True},
        },
    }


def _mime(imagen: bytes) -> str:
    if imagen.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(imagen) >= 12 and imagen[:4] == b"RIFF" and imagen[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def parsear(respuesta: dict[str, Any]) -> RevisionContenido:
    texto = respuesta["choices"][0]["message"]["content"]
    if isinstance(texto, list):
        texto = "".join(b.get("text", "") for b in texto)
    datos = json.loads(texto)
    if isinstance(datos, dict):
        if isinstance(datos.get("motivo"), str):
            # Algunos proveedores no respetan el largo pedido; recortar no cambia la decisión.
            datos["motivo"] = datos["motivo"].strip()[:MAX_MOTIVO]
        # La categoría manda: un "apta" incoherente con la categoría se corrige hacia el rechazo.
        datos["apta"] = datos.get("categoria") == "apta"
    return RevisionContenido.model_validate(datos)


def revisar_contenido(
    imagenes: list[bytes],
    medio: Medio,
    *,
    http: httpx.Client | None = None,
    proveedores: list[Proveedor] | None = None,
) -> RevisionContenido | None:
    """Revisa el contenido con el modelo de visión. None si no se pudo revisar (no bloquea).

    Con DEMO=1 se graba y reproduce por contenido de las imágenes (app.ia.demo).
    """
    if not imagenes:
        return None
    try:
        return demo.con_cache(
            "prefiltro",
            demo.clave_bytes(medio.encode(), *imagenes),
            lambda: en_cascada(
                lambda prov: construir_payload(imagenes, medio, prov.modelo, imagen_como_objeto=prov.imagen_como_objeto),
                parsear,
                http=http,
                proveedores=proveedores,
                intentos=1,
            ),
            RevisionContenido,
        )
    except (ErrorConfiguracion, ErrorServicioIA, ErrorVision) as e:
        log.warning("Filtro de contenido no disponible, se continúa sin él: %s", e)
        return None
