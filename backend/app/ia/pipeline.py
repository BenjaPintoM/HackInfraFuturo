"""Pipeline de un ticket recién creado: video → fotogramas → Mistral → Open-Meteo → riesgo.

Uso desde el webhook (#6), en un BackgroundTask de FastAPI:

    from app.ia.pipeline import procesar_ticket
    background_tasks.add_task(procesar_ticket, supabase, ticket_id, ruta_video, lat, lng)

Transiciones (contracts/README.md §4):
- escena válida            → 'analizado' con analisis, clima, riesgo, jurisdicción y foto_antes_url
- escena inválida o falla de la IA (tras 1 reintento) → 'descartado'
- falla Open-Meteo         → se queda en 'recibido' y se lanza ErrorClima (se puede reintentar)
- falta MISTRAL_API_KEY    → se queda en 'recibido' y se lanza ErrorConfiguracion
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx

from app.contrato import AnalisisVision, Clima, Jurisdiccion, RiesgoDetalle, validar_transicion
from app.ia.clima import obtener_clima
from app.ia.frames import ErrorFotogramas, Fotograma, mejores_fotogramas
from app.ia.riesgo import calcular_riesgo, determinar_jurisdiccion
from app.ia.vision import ErrorVision, analizar_fotogramas

log = logging.getLogger(__name__)

BUCKET_FOTOS = os.getenv("SUPABASE_BUCKET_FOTOS", "fotos")


@dataclass(frozen=True)
class ResultadoAnalisis:
    estado: Literal["analizado", "descartado"]
    analisis: AnalisisVision | None = None
    clima: Clima | None = None
    riesgo_detalle: RiesgoDetalle | None = None
    jurisdiccion: Jurisdiccion | None = None
    foto_antes_jpeg: bytes | None = None
    motivo: str | None = None  # por qué se descartó; se usa en el mensaje al vecino


def analizar_video(
    video: Path | str,
    lat: float,
    lng: float,
    *,
    http: httpx.Client | None = None,
    fotogramas: list[Fotograma] | None = None,
) -> ResultadoAnalisis:
    """Corre todo el análisis sin tocar la base de datos."""
    try:
        fotogramas = fotogramas or mejores_fotogramas(video)
        analisis = analizar_fotogramas(fotogramas, http=http)
    except (ErrorFotogramas, ErrorVision) as e:
        log.warning("Análisis fallido, se descarta: %s", e)
        return ResultadoAnalisis(estado="descartado", motivo="No pudimos analizar el video. Intenta grabarlo de nuevo con más luz.")

    if not analisis.escena_valida:
        return ResultadoAnalisis(estado="descartado", analisis=analisis, motivo=analisis.descripcion)

    clima = obtener_clima(lat, lng, http=http)  # ErrorClima se propaga: el ticket queda 'recibido'
    return ResultadoAnalisis(
        estado="analizado",
        analisis=analisis,
        clima=clima,
        riesgo_detalle=calcular_riesgo(analisis, clima),
        jurisdiccion=determinar_jurisdiccion(analisis),
        foto_antes_jpeg=fotogramas[analisis.fotograma_principal].jpeg,
    )


def campos_ticket(resultado: ResultadoAnalisis, foto_antes_url: str | None) -> dict[str, Any]:
    """Columnas de `tickets` a actualizar (formato JSON, listo para Supabase)."""
    def dump(m: Any) -> Any:
        return m.model_dump(mode="json") if m is not None else None

    return {
        "estado": resultado.estado,
        "analisis": dump(resultado.analisis),
        "clima": dump(resultado.clima),
        "riesgo_detalle": dump(resultado.riesgo_detalle),
        "riesgo": resultado.riesgo_detalle.nivel if resultado.riesgo_detalle else None,
        "jurisdiccion": resultado.jurisdiccion,
        "foto_antes_url": foto_antes_url,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def guardar_resultado(supabase: Any, ticket_id: int, resultado: ResultadoAnalisis) -> dict[str, Any]:
    """Sube la foto del antes y actualiza el ticket. Solo actualiza si sigue en 'recibido'."""
    validar_transicion("recibido", resultado.estado)
    foto_url = None
    if resultado.foto_antes_jpeg:
        ruta = f"antes/{ticket_id}.jpg"
        almacen = supabase.storage.from_(BUCKET_FOTOS)
        almacen.upload(ruta, resultado.foto_antes_jpeg, {"content-type": "image/jpeg", "upsert": "true"})
        foto_url = almacen.get_public_url(ruta)
    campos = campos_ticket(resultado, foto_url)
    (
        supabase.table("tickets")
        .update(campos)
        .eq("id", ticket_id)
        .eq("estado", "recibido")  # evita pisar un ticket que otro proceso ya movió
        .execute()
    )
    return campos


def procesar_ticket(supabase: Any, ticket_id: int, video: Path | str, lat: float, lng: float) -> ResultadoAnalisis:
    resultado = analizar_video(video, lat, lng)
    guardar_resultado(supabase, ticket_id, resultado)
    log.info("Ticket %s → %s (%s)", ticket_id, resultado.estado,
             resultado.riesgo_detalle.nivel if resultado.riesgo_detalle else resultado.motivo)
    return resultado


def crear_cliente_supabase() -> Any:
    """Cliente con service_role (el backend escribe; la RLS protege las lecturas del frontend)."""
    from supabase import create_client

    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
