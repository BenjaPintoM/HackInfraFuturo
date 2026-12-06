"""Emisión del oficio PDF de respaldo (#15).

Se ejecuta al cerrar un ticket (desde app.services.cierre) y también a pedido con
`POST /api/tickets/{id}/oficio` para regenerarlo. Pasos:
1. Lee el ticket (debe estar `cerrado`).
2. Descarga las fotos del antes y del después (si una falla, el oficio sale sin ella).
3. Redacta el resumen con Gemini; si la IA falla usa un resumen determinista.
4. Renderiza la plantilla HTML y la convierte a PDF (app.services.oficio_pdf).
5. Sube `oficios/<id>.pdf` al bucket y guarda la URL en `tickets.oficio_url`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from app.config import settings
from app.contrato import Ticket
from app.ia.redaccion import redactar_resumen, resumen_respaldo
from app.services.cierre import descargar_foto
from app.services.oficio_pdf import DatosOficio, generar_pdf
from app.services.supabase_client import TicketRepository
from app.services.whatsapp import build_tracking_url

logger = logging.getLogger(__name__)


class OficioNoEmitible(ValueError):
    """El ticket no existe o todavía no está cerrado."""


class ErrorOficio(RuntimeError):
    """Falló la generación, la subida o el guardado del oficio."""


def _foto(url: str | None, descargar: Callable[[str], bytes], ticket_id: int, cual: str) -> bytes | None:
    if not url:
        return None
    try:
        return descargar(url)
    except Exception as exc:
        logger.warning("Oficio #%s: no se pudo descargar la foto del %s (%s); sale sin ella.", ticket_id, cual, exc)
        return None


def _resumen(ticket: Ticket, redactar: Callable[[Ticket], str]) -> str:
    try:
        return redactar(ticket)
    except Exception as exc:
        logger.warning("Oficio #%s: la IA no redactó el resumen (%s); se usa el de respaldo.", ticket.id, exc)
        return resumen_respaldo(ticket)


def emitir_oficio(
    ticket_id: int,
    *,
    repo: TicketRepository,
    redactar: Callable[[Ticket], str] = redactar_resumen,
    descargar: Callable[[str], bytes] = descargar_foto,
    generar: Callable[[DatosOficio], bytes] = generar_pdf,
    ahora: datetime | None = None,
) -> Ticket:
    """Genera, sube y registra el oficio. Devuelve el ticket con `oficio_url`.

    Lanza OficioNoEmitible (ticket inexistente o no cerrado) o ErrorOficio (cualquier
    otra falla). Quien lo llama en segundo plano debe capturarlas.
    """
    try:
        ticket = repo.get_ticket(ticket_id)
    except Exception as exc:
        raise ErrorOficio(f"No se pudo leer el ticket #{ticket_id}: {exc}") from exc
    if ticket is None:
        raise OficioNoEmitible(f"El ticket #{ticket_id} no existe.")
    if ticket.estado != "cerrado":
        raise OficioNoEmitible(f"El ticket #{ticket_id} está '{ticket.estado}'; el oficio se emite al cerrarse.")

    datos = DatosOficio(
        ticket=ticket,
        resumen=_resumen(ticket, redactar),
        emitido_en=ahora or datetime.now(UTC),
        municipalidad=settings.oficio_municipalidad,
        foto_antes=_foto(ticket.foto_antes_url, descargar, ticket_id, "antes"),
        foto_despues=_foto(ticket.foto_despues_url, descargar, ticket_id, "después"),
        url_seguimiento=build_tracking_url(ticket.id, settings.app_base_url),
    )
    try:
        pdf = generar(datos)
    except Exception as exc:
        raise ErrorOficio(f"No se pudo generar el PDF del ticket #{ticket_id}: {exc}") from exc

    try:
        url = repo.upload_oficio(ticket_id, pdf)
        # Sin expected_estado: solo agrega la URL y no compite con la máquina de estados.
        actualizado = repo.update_ticket(ticket_id, {"oficio_url": url})
    except Exception as exc:
        raise ErrorOficio(f"No se pudo guardar el oficio del ticket #{ticket_id}: {exc}") from exc

    logger.info("Oficio del ticket #%s emitido (%d KB): %s", ticket_id, len(pdf) // 1024, url)
    return actualizado


def emitir_oficio_en_segundo_plano(ticket_id: int, *, repo: TicketRepository) -> Ticket | None:
    """Versión para tareas en segundo plano: nunca lanza."""
    try:
        return emitir_oficio(ticket_id, repo=repo)
    except Exception as exc:
        logger.warning("Oficio del ticket #%s no emitido: %s", ticket_id, exc)
        return None
