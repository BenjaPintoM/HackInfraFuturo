"""Pipeline de un ticket recién creado: video → fotogramas → filtro previo → visión → Open-Meteo → riesgo.

Uso desde el webhook (#6), en un BackgroundTask de FastAPI:

    from app.ia.pipeline import procesar_ticket
    background_tasks.add_task(procesar_ticket, supabase, ticket_id, ruta_video, lat, lng)

Transiciones (contracts/README.md §4):
- escena válida            → 'analizado' con analisis, clima, riesgo, jurisdicción y foto_antes_url
- fotogramas inservibles o contenido inadecuado (app.ia.prefiltro) → 'descartado' sin foto del antes
- escena inválida, video ilegible o salida de Mistral inválida (tras 1 reintento) → 'descartado'
- Mistral caído o con rate limit (tras 1 reintento) → queda 'recibido', se lanza ErrorServicioIA
- sin key, sin saldo, modelo inexistente o payload rechazado → queda 'recibido', se lanza ErrorConfiguracion
- falla Open-Meteo → queda 'recibido', se lanza ErrorClima
Nunca se descarta un ticket por una falla nuestra: el vecino no tiene que volver a grabar.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx

from app.config import settings
from app.contrato import AnalisisVision, Clima, Jurisdiccion, RiesgoDetalle, Ticket, validar_transicion
from app.ia.clima import obtener_clima
from app.ia import prefiltro
from app.ia.frames import ErrorCalidad, ErrorFotogramas, Fotograma, mejores_fotogramas
from app.ia.riesgo import calcular_riesgo, determinar_jurisdiccion
from app.ia.vision import ErrorVision, analizar_fotogramas
from app.services.gamificacion import (
    GamificacionService,
    formatear_resumen_puntos,
    registrar as registrar_gamificacion,
)
from app.services.whatsapp import WhatsAppNotifier, get_whatsapp_notifier

log = logging.getLogger(__name__)

MOTIVO_ILEGIBLE = "No pudimos analizar el video. Intenta grabarlo de nuevo con más luz."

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
    except ErrorCalidad as e:
        log.info("Video descartado por calidad (%s)", e.codigo)
        return ResultadoAnalisis(estado="descartado", motivo=e.mensaje)
    except ErrorFotogramas as e:
        log.warning("Análisis fallido, se descarta: %s", e)
        return ResultadoAnalisis(estado="descartado", motivo=MOTIVO_ILEGIBLE)

    # Filtro previo de contenido: lo inadecuado no se analiza ni se publica como foto del antes.
    revision = prefiltro.revisar_contenido([f.jpeg for f in fotogramas], "video", http=http)
    if revision is not None and not revision.apta:
        log.info("Video descartado por el filtro de contenido (%s): %s", revision.categoria, revision.motivo)
        return ResultadoAnalisis(estado="descartado", motivo=revision.mensaje("video"))

    try:
        analisis = analizar_fotogramas(fotogramas, http=http)
    except ErrorVision as e:
        log.warning("Análisis fallido, se descarta: %s", e)
        return ResultadoAnalisis(estado="descartado", motivo=MOTIVO_ILEGIBLE)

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


def _guardar_resultado_con_fila(
    supabase: Any,
    ticket_id: int,
    resultado: ResultadoAnalisis,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Sube la foto del antes y actualiza el ticket si sigue en 'recibido'.

    Devuelve `(campos, fila_actualizada)`. `fila_actualizada` es `None` si ningún
    registro fue modificado (por ejemplo, si otro proceso ya movió el ticket).
    """
    validar_transicion("recibido", resultado.estado)
    foto_url = None
    if resultado.foto_antes_jpeg:
        ruta = f"antes/{ticket_id}.jpg"
        almacen = supabase.storage.from_(settings.supabase_storage_bucket)
        almacen.upload(ruta, resultado.foto_antes_jpeg, {"content-type": "image/jpeg", "upsert": "true"})
        foto_url = almacen.get_public_url(ruta)
    campos = campos_ticket(resultado, foto_url)
    resp = (
        supabase.table("tickets")
        .update(campos)
        .eq("id", ticket_id)
        .eq("estado", "recibido")  # evita pisar un ticket que otro proceso ya movió
        .execute()
    )
    data = getattr(resp, "data", None)
    fila = data[0] if isinstance(data, list) and data else None
    return campos, fila


def guardar_resultado(supabase: Any, ticket_id: int, resultado: ResultadoAnalisis) -> dict[str, Any]:
    """Sube la foto del antes y actualiza el ticket. Solo actualiza si sigue en 'recibido'."""
    campos, _ = _guardar_resultado_con_fila(supabase, ticket_id, resultado)
    return campos


def procesar_ticket(
    supabase: Any,
    ticket_id: int,
    video: Path | str,
    lat: float,
    lng: float,
    *,
    whatsapp: WhatsAppNotifier | None = None,
    gamificacion: GamificacionService | None = None,
) -> ResultadoAnalisis:
    resultado = analizar_video(video, lat, lng)
    _, fila = _guardar_resultado_con_fila(supabase, ticket_id, resultado)
    log.info("Ticket %s → %s (%s)", ticket_id, resultado.estado,
             resultado.riesgo_detalle.nivel if resultado.riesgo_detalle else resultado.motivo)
    if fila is not None:
        try:
            ticket = Ticket.model_validate(fila)
            res_gam = registrar_gamificacion(ticket, resultado.estado, service=gamificacion)
            resumen_puntos = formatear_resumen_puntos(res_gam)
            notifier = whatsapp or get_whatsapp_notifier()
            if resultado.estado == "analizado":
                if resumen_puntos:
                    try:
                        notifier.notificar_vecino_ticket_creado(ticket, resumen_puntos=resumen_puntos)
                    except TypeError:
                        notifier.notificar_vecino_ticket_creado(ticket)
                else:
                    notifier.notificar_vecino_ticket_creado(ticket)
            else:
                notifier.notificar_vecino_descartado(ticket, motivo=resultado.motivo)
        except Exception as exc:
            log.warning("No se pudo notificar al vecino para ticket #%s: %s", ticket_id, exc)
    return resultado


def crear_cliente_supabase() -> Any:
    """Cliente con service_role (el backend escribe; la RLS protege las lecturas del frontend)."""
    from supabase import create_client

    return create_client(settings.supabase_url, settings.supabase_service_role_key)
