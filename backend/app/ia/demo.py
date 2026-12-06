"""Caché genérico en disco para el modo demo (DEMO=1).

Permite grabar respuestas reales de IA y clima y reproducirlas sin red ni créditos
durante la demostración en vivo. Si la llamada real falla sin caché exacto, usa
`_default.json` del tipo correspondiente cuando existe y es válido.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.config import settings
from app.contrato import Clima

log = logging.getLogger(__name__)

M = TypeVar("M", bound=BaseModel)

_DIR_BACKEND = Path(__file__).resolve().parents[2]
_RE_TIPO = re.compile(r"^[a-z_]+\Z")
_RE_CLAVE = re.compile(r"^[A-Za-z0-9_.-]+\Z")


def directorio_cache() -> Path:
    """Devuelve el directorio de caché configurado, relativo a backend/ si no es absoluto."""
    ruta = Path(getattr(settings, "demo_cache_dir", "demo_cache"))
    return ruta if ruta.is_absolute() else _DIR_BACKEND / ruta


def clave_bytes(*partes: bytes) -> str:
    """Genera una clave estable de 16 hex a partir de bytes con prefijo de largo."""
    hasher = hashlib.sha256()
    for parte in partes:
        hasher.update(len(parte).to_bytes(8, "big"))
        hasher.update(parte)
    return hasher.hexdigest()[:16]


def clave_coordenadas(lat: float, lng: float) -> str:
    """Formatea coordenadas con 3 decimales como nombre de archivo seguro."""
    return f"{lat:.3f}_{lng:.3f}"


def _validar_identificadores(tipo: str, clave: str) -> None:
    if not _RE_TIPO.fullmatch(tipo):
        raise ValueError(f"Tipo de caché inválido: {tipo!r}")
    if not _RE_CLAVE.fullmatch(clave) or ".." in clave or clave == ".":
        raise ValueError(f"Clave de caché inválida: {clave!r}")


def _leer_cache(ruta: Path, modelo: type[M], tipo: str, etiqueta: str) -> M | None:
    try:
        contenido = ruta.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        log.warning("DEMO: no se pudo leer caché para %s (%s): %s", tipo, etiqueta, exc)
        return None
    try:
        return modelo.model_validate_json(contenido)
    except (ValidationError, ValueError) as exc:
        log.warning("DEMO: caché inválido para %s (%s): %s", tipo, etiqueta, exc)
        return None


def _escribir_atomico(ruta: Path, contenido: str, tipo: str, clave: str) -> None:
    ruta_tmp: Path | None = None
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=ruta.parent,
            prefix=f".{clave}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            ruta_tmp = Path(tmp.name)
            tmp.write(contenido)
        os.replace(ruta_tmp, ruta)
    except Exception as exc:
        log.warning("DEMO: no se pudo guardar caché para %s (%s): %s", tipo, clave, exc)
        if ruta_tmp is not None:
            try:
                ruta_tmp.unlink(missing_ok=True)
            except OSError:
                pass


def con_cache(
    tipo: str,
    clave: str,
    real: Callable[[], M],
    modelo: type[M],
    *,
    al_reproducir: Callable[[M], M] | None = None,
    activo: bool | None = None,
    directorio: Path | None = None,
) -> M:
    """Ejecuta `real()` con grabación/reproducción en disco cuando el modo demo está activo."""
    _validar_identificadores(tipo, clave)

    usar_cache = settings.demo if activo is None else activo
    if not usar_cache:
        return real()

    base = directorio_cache() if directorio is None else directorio
    carpeta = base / tipo
    ruta = carpeta / f"{clave}.json"

    cacheado = _leer_cache(ruta, modelo, tipo, clave)
    if cacheado is not None:
        log.info("DEMO: %s desde caché (%s)", tipo, clave)
        return al_reproducir(cacheado) if al_reproducir is not None else cacheado

    try:
        resultado = real()
    except Exception as exc:
        por_defecto = _leer_cache(carpeta / "_default.json", modelo, tipo, "_default")
        if por_defecto is not None:
            log.warning(
                "DEMO: %s falló (%s); se usa el escenario por defecto",
                tipo,
                exc,
            )
            return al_reproducir(por_defecto) if al_reproducir is not None else por_defecto
        raise

    _escribir_atomico(ruta, resultado.model_dump_json(indent=2), tipo, clave)
    return resultado


def rebasar_clima(clima: Clima, ahora: datetime | None = None) -> Clima:
    """Desplaza `hora_rafaga_max` al instante actual preservando su zona horaria."""
    referencia = datetime.now(UTC) if ahora is None else ahora
    if referencia.tzinfo is None:
        referencia = referencia.replace(tzinfo=UTC)
    consultado = clima.consultado_en
    if consultado.tzinfo is None:
        consultado = consultado.replace(tzinfo=UTC)
    desplazamiento = referencia - consultado
    return clima.model_copy(
        update={
            "hora_rafaga_max": clima.hora_rafaga_max + desplazamiento,
            "consultado_en": referencia,
        }
    )
