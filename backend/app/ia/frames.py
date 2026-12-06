"""Extracción de fotogramas: 1 cada 2 s con FFmpeg, filtro de calidad y selección de los 3 más nítidos.

La nitidez se mide con la varianza del Laplaciano (OpenCV): una imagen borrosa
tiene pocos bordes y por lo tanto poca varianza.
"""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

SEGUNDOS_ENTRE_FOTOGRAMAS = 2
CANTIDAD_A_ELEGIR = 3
ANCHO_MAX = 1280  # suficiente para Mistral y mantiene el payload liviano
CALIDAD_JPEG = 85


class ErrorFotogramas(RuntimeError):
    pass


class ErrorCalidad(ErrorFotogramas):
    """Ningún fotograma pasa el filtro de calidad (app.ia.prefiltro); `mensaje` va al vecino."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(f"{codigo}: {mensaje}")
        self.codigo = codigo
        self.mensaje = mensaje


@dataclass(frozen=True)
class Fotograma:
    segundo: float  # posición aproximada en el video
    nitidez: float  # varianza del Laplaciano
    jpeg: bytes


def nitidez(imagen: np.ndarray) -> float:
    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY) if imagen.ndim == 3 else imagen
    return float(cv2.Laplacian(gris, cv2.CV_64F).var())


def extraer_fotogramas(video: Path | str, cada_s: float = SEGUNDOS_ENTRE_FOTOGRAMAS) -> list[np.ndarray]:
    """Devuelve 1 fotograma cada `cada_s` segundos (BGR), en orden temporal."""
    video = Path(video)
    if not video.is_file():
        raise ErrorFotogramas(f"No existe el video {video}")
    with tempfile.TemporaryDirectory(prefix="fotogramas_") as tmp:
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
            "-i", str(video),
            # fps=1/2 toma un cuadro cada 2 s; scale limita el ancho conservando proporción
            "-vf", f"fps=1/{cada_s},scale='min({ANCHO_MAX},iw)':-2",
            "-q:v", "2",
            str(Path(tmp) / "f_%04d.jpg"),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=60)
        except FileNotFoundError as e:
            raise ErrorFotogramas("FFmpeg no está instalado") from e
        except subprocess.CalledProcessError as e:
            raise ErrorFotogramas(f"FFmpeg falló: {e.stderr.decode(errors='replace').strip()}") from e
        except subprocess.TimeoutExpired as e:
            raise ErrorFotogramas("FFmpeg tardó más de 60 s") from e
        imagenes = [cv2.imread(str(p)) for p in sorted(Path(tmp).glob("f_*.jpg"))]
    imagenes = [i for i in imagenes if i is not None]
    if not imagenes:
        raise ErrorFotogramas("El video no tiene fotogramas legibles")
    return imagenes


def seleccionar_nitidos(
    imagenes: list[np.ndarray], n: int = CANTIDAD_A_ELEGIR, cada_s: float = SEGUNDOS_ENTRE_FOTOGRAMAS
) -> list[Fotograma]:
    """Los `n` fotogramas más nítidos, devueltos en orden temporal (como los vio el vecino)."""
    puntuados = [(i, nitidez(img)) for i, img in enumerate(imagenes)]
    mejores = sorted(puntuados, key=lambda x: x[1], reverse=True)[:n]
    resultado = []
    for i, score in sorted(mejores):
        ok, buf = cv2.imencode(".jpg", imagenes[i], [cv2.IMWRITE_JPEG_QUALITY, CALIDAD_JPEG])
        if not ok:
            raise ErrorFotogramas(f"No se pudo codificar el fotograma {i}")
        resultado.append(Fotograma(segundo=i * cada_s, nitidez=score, jpeg=buf.tobytes()))
    return resultado


def mejores_fotogramas(video: Path | str) -> list[Fotograma]:
    """Atajo del pipeline: extrae, descarta los fotogramas inservibles y selecciona."""
    # Import diferido: prefiltro importa vision, que importa este módulo.
    from app.ia.prefiltro import filtrar_por_calidad

    aptas, problema = filtrar_por_calidad(extraer_fotogramas(video), "video")
    if problema is not None:
        raise ErrorCalidad(problema.codigo, problema.mensaje)
    return seleccionar_nitidos(aptas)
