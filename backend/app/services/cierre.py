"""Verificación automática de la foto del después y cierre del ticket (#14).

Flujo ejecutado en segundo plano tras `POST /api/tickets/{id}/foto-despues`:
1. Obtiene el ticket y valida que siga `despachado` con `foto_despues_url`.
2. Descarga la foto del después (obligatoria) y la del antes (opcional).
3. Invoca `verificar_despeje` para comparar antes vs. después.
4. Si `despejado=True` y `confianza >= UMBRAL_CONFIANZA`, cierra el ticket
   (`despachado` → `cerrado`) con control optimista de estado, avisa al vecino y
   emite el oficio PDF de respaldo (#15, app.services.oficio).
5. En caso contrario mantiene el ticket `despachado` y avisa a la cuadrilla por
   WhatsApp para que suba una nueva foto.
"""

from __future__ import annotations

from datetime import datetime, timezone

import logging
from collections.abc import Callable

import httpx

from app.config import settings
from app.contrato import VerificacionDespeje
from app.ia.verificacion import verificar_despeje
from app.ia.vision import ErrorConfiguracion, ErrorServicioIA, ErrorVision
from app.services.gamificacion import (
    GamificacionService,
    formatear_resumen_puntos,
    registrar as registrar_gamificacion,
)
from app.services.supabase_client import (
    ConcurrentStateError,
    SupabaseAPIError,
    TicketRepository,
)
from app.services.whatsapp import WhatsAppNotifier, mask_phone

logger = logging.getLogger(__name__)

UMBRAL_CONFIANZA = 0.6
MAX_FOTO_BYTES = 10 * 1024 * 1024
TIMEOUT_DESCARGA_S = 20.0


def descargar_foto(url: str, *, http: httpx.Client | None = None) -> bytes:
    """Descarga una foto por HTTP respetando redirecciones y el límite de tamaño.

    No modifica ni recorta la URL (las URLs públicas de Supabase pueden llevar `?v=...`).
    Lanza `httpx.HTTPError` ante fallos HTTP/red y `ValueError` si supera `MAX_FOTO_BYTES`.
    """
    cliente = http or httpx.Client(timeout=TIMEOUT_DESCARGA_S, follow_redirects=True)
    try:
        with cliente.stream("GET", url, follow_redirects=True) as resp:
            resp.raise_for_status()
            content_length = resp.headers.get("content-length")
            if content_length is not None and content_length.strip().isdigit():
                if int(content_length.strip()) > MAX_FOTO_BYTES:
                    raise ValueError(
                        f"La foto supera el límite permitido de {MAX_FOTO_BYTES} bytes."
                    )

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes():
                total += len(chunk)
                if total > MAX_FOTO_BYTES:
                    raise ValueError(
                        f"La foto supera el límite permitido de {MAX_FOTO_BYTES} bytes."
                    )
                chunks.append(chunk)
            return b"".join(chunks)
    finally:
        if http is None:
            cliente.close()


def mensaje_cuadrilla_reintento(ticket_id: int, resultado: VerificacionDespeje) -> str:
    """Construye el mensaje por WhatsApp a la cuadrilla cuando el despeje no queda confirmado."""
    if resultado.despejado:
        encabezado = (
            f"GuardaRed — Ticket #{ticket_id}: "
            "no se pudo confirmar con claridad el despeje en la foto del después."
        )
    else:
        encabezado = (
            f"GuardaRed — Ticket #{ticket_id}: "
            "la foto del después no confirma el despeje."
        )
    return (
        f"{encabezado}\n"
        f"Motivo: {resultado.descripcion}\n"
        "Sube otra foto donde se vea el mismo tramo del cable sin ramas cerca."
    )


def _telefono_cuadrilla() -> str:
    return (settings.cuadrilla_whatsapp_phone or "").strip() or (
        settings.jefe_cuadrilla_phone or ""
    ).strip()


def _ejecutar_verificacion(
    ticket_id: int,
    *,
    repo: TicketRepository,
    whatsapp: WhatsAppNotifier,
    verificar: Callable[..., VerificacionDespeje],
    descargar: Callable[[str], bytes],
    emitir: Callable[..., object] | None,
    gamificacion: GamificacionService | None = None,
) -> VerificacionDespeje | None:
    try:
        ticket = repo.get_ticket(ticket_id)
    except (SupabaseAPIError, Exception) as exc:
        logger.warning(
            "No se pudo consultar el ticket #%s para verificación de cierre: %s",
            ticket_id,
            exc,
        )
        return None

    if ticket is None:
        logger.info("Verificación omitida: ticket #%s no encontrado.", ticket_id)
        return None
    if ticket.estado != "despachado":
        logger.info(
            "Verificación omitida: ticket #%s en estado '%s' (se esperaba 'despachado').",
            ticket_id,
            ticket.estado,
        )
        return None
    if not ticket.foto_despues_url:
        logger.info(
            "Verificación omitida: ticket #%s sin foto_despues_url.",
            ticket_id,
        )
        return None

    try:
        foto_despues = descargar(ticket.foto_despues_url)
    except Exception as exc:
        logger.warning(
            "Error descargando la foto del después del ticket #%s (%s): %s",
            ticket_id,
            ticket.foto_despues_url,
            exc,
        )
        return None

    foto_antes: bytes | None = None
    if ticket.foto_antes_url:
        try:
            foto_antes = descargar(ticket.foto_antes_url)
        except Exception as exc:
            logger.warning(
                "Error descargando la foto del antes del ticket #%s (%s); "
                "se continúa verificando solo con la foto del después: %s",
                ticket_id,
                ticket.foto_antes_url,
                exc,
            )
            foto_antes = None

    try:
        resultado = verificar(foto_despues, foto_antes)
    except (ErrorVision, ErrorConfiguracion, ErrorServicioIA) as exc:
        logger.warning(
            "Error de IA (%s) verificando el ticket #%s: %s. El ticket permanece 'despachado'.",
            type(exc).__name__,
            ticket_id,
            exc,
        )
        return None
    except Exception as exc:
        logger.warning(
            "Error inesperado al verificar el despeje del ticket #%s: %s. "
            "El ticket permanece 'despachado'.",
            ticket_id,
            exc,
        )
        return None

    if resultado.despejado and resultado.confianza >= UMBRAL_CONFIANZA:
        try:
            updated = repo.update_ticket(
                ticket_id,
                {
                    "estado": "cerrado",
                    "closed_at": datetime.now(timezone.utc).isoformat(),
                    "verificacion": resultado.model_dump(mode="json"),
                },
                expected_estado="despachado",
            )
        except ConcurrentStateError as exc:
            logger.info(
                "Ticket #%s cambió de estado antes de cerrarse (%s); se omite notificación.",
                ticket_id,
                exc,
            )
            return resultado
        except (SupabaseAPIError, Exception) as exc:
            logger.warning(
                "No se pudo cerrar el ticket #%s en Supabase: %s",
                ticket_id,
                exc,
            )
            return None

        res_gam = registrar_gamificacion(updated, "cerrado", service=gamificacion)
        resumen_puntos = formatear_resumen_puntos(res_gam)

        try:
            if resumen_puntos:
                try:
                    whatsapp.notificar_vecino_cierre(updated, resumen_puntos=resumen_puntos)
                except TypeError:
                    whatsapp.notificar_vecino_cierre(updated)
            else:
                whatsapp.notificar_vecino_cierre(updated)
        except Exception as exc:
            logger.warning(
                "Ticket #%s cerrado, pero falló la notificación al vecino por WhatsApp: %s",
                ticket_id,
                exc,
            )

        logger.info(
            "Ticket #%s cerrado (despeje verificado, confianza %.2f)",
            ticket_id,
            resultado.confianza,
        )

        if emitir is None:
            # Import diferido: app.services.oficio importa descargar_foto de este módulo.
            from app.services.oficio import emitir_oficio_en_segundo_plano as emitir
        emitido = None
        try:
            emitido = emitir(ticket_id, repo=repo)
        except Exception as exc:
            logger.warning("Ticket #%s cerrado, pero falló la emisión del oficio: %s", ticket_id, exc)

        if emitido is not None and getattr(emitido, "oficio_url", None):
            notificar_oficio = getattr(whatsapp, "notificar_vecino_oficio", None)
            if callable(notificar_oficio):
                try:
                    notificar_oficio(emitido)
                except Exception as exc:
                    logger.warning(
                        "Oficio #%s emitido, pero falló el envío del PDF por WhatsApp: %s",
                        ticket_id,
                        exc,
                    )
        return resultado

    # Rechazo: se guarda el resultado para que la UI pida otra foto (#54).
    try:
        repo.update_ticket(
            ticket_id,
            {"verificacion": resultado.model_dump(mode="json")},
            expected_estado="despachado",
        )
    except ConcurrentStateError as exc:
        logger.info(
            "Ticket #%s cambió de estado antes de guardar la verificación (%s).",
            ticket_id,
            exc,
        )
    except Exception as exc:
        logger.warning(
            "No se pudo guardar la verificación rechazada del ticket #%s: %s",
            ticket_id,
            exc,
        )

    phone = _telefono_cuadrilla()
    if not phone:
        logger.warning(
            "Ticket #%s sin despeje confirmado (despejado=%s, confianza=%.2f), "
            "pero no hay teléfono de cuadrilla configurado para notificar.",
            ticket_id,
            resultado.despejado,
            resultado.confianza,
        )
        return resultado

    mensaje = mensaje_cuadrilla_reintento(ticket_id, resultado)
    try:
        whatsapp.enviar_mensaje(phone, mensaje)
    except Exception as exc:
        logger.warning(
            "No se pudo enviar aviso de nueva foto a %s para ticket #%s: %s",
            mask_phone(phone),
            ticket_id,
            exc,
        )
    else:
        logger.info(
            "Ticket #%s sigue 'despachado' (despejado=%s, confianza=%.2f); "
            "aviso enviado a cuadrilla %s.",
            ticket_id,
            resultado.despejado,
            resultado.confianza,
            mask_phone(phone),
        )
    return resultado


def verificar_y_cerrar(
    ticket_id: int,
    *,
    repo: TicketRepository,
    whatsapp: WhatsAppNotifier,
    verificar: Callable[..., VerificacionDespeje] = verificar_despeje,
    descargar: Callable[[str], bytes] = descargar_foto,
    emitir: Callable[..., object] | None = None,
    gamificacion: GamificacionService | None = None,
) -> VerificacionDespeje | None:
    """Verifica la foto del después y cierra el ticket (con su oficio) o solicita una nueva foto.

    Se ejecuta como tarea en segundo plano: nunca lanza excepciones.
    """
    try:
        return _ejecutar_verificacion(
            ticket_id,
            repo=repo,
            whatsapp=whatsapp,
            verificar=verificar,
            descargar=descargar,
            emitir=emitir,
            gamificacion=gamificacion,
        )
    except Exception:
        logger.exception(
            "Error inesperado en la tarea de verificación del ticket #%s.",
            ticket_id,
        )
        return None
