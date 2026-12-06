"""Endpoints REST de tickets para el frontend, el agente de voz y la cuadrilla."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.contrato import Ticket, TicketPublico, TransicionInvalida, validar_transicion
from app.services.supabase_client import (
    SupabaseAPIError,
    SupabaseConfigError,
    TicketRepository,
    get_ticket_repo,
)

router = APIRouter(prefix="/api/tickets", tags=["tickets"])

ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB


class AceptarOrdenRequest(BaseModel):
    aceptado: bool = True
    empresa_id: int | None = Field(default=None, ge=1)


def _get_ticket_or_404(repo: TicketRepository, ticket_id: int) -> Ticket:
    try:
        ticket = repo.get_ticket(ticket_id)
    except SupabaseConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No encontramos el ticket #{ticket_id}.",
        )
    return ticket


@router.get("/{ticket_id}/publico", response_model=TicketPublico)
def obtener_ticket_publico(
    ticket_id: int,
    repo: TicketRepository = Depends(get_ticket_repo),
) -> TicketPublico:
    """Devuelve la vista pública del ticket (sin teléfono ni análisis interno)."""
    ticket = _get_ticket_or_404(repo, ticket_id)
    return ticket.a_publico()


@router.post("/{ticket_id}/aprobar", response_model=Ticket)
def aprobar_despacho(
    ticket_id: int,
    repo: TicketRepository = Depends(get_ticket_repo),
) -> Ticket:
    """Aprueba el despacho municipal: pasa el ticket de `analizado` a `aprobado`."""
    ticket = _get_ticket_or_404(repo, ticket_id)
    try:
        validar_transicion(ticket.estado, "aprobado")
    except TransicionInvalida as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    try:
        return repo.update_ticket(ticket_id, {"estado": "aprobado"})
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/{ticket_id}/aceptar-orden", response_model=Ticket)
def aceptar_orden(
    ticket_id: int,
    body: AceptarOrdenRequest | None = None,
    repo: TicketRepository = Depends(get_ticket_repo),
) -> Ticket:
    """Registra la respuesta del jefe de cuadrilla (tool `aceptar_orden` de ElevenLabs).

    Si `aceptado=True`, pasa de `aprobado` a `despachado` y asigna `empresa_id`.
    Si `aceptado=False`, mantiene el ticket en `aprobado` para poder reintentar la llamada.
    """
    payload = body or AceptarOrdenRequest()
    ticket = _get_ticket_or_404(repo, ticket_id)

    if not payload.aceptado:
        if ticket.estado != "aprobado":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"El ticket está en estado '{ticket.estado}', no en 'aprobado'.",
            )
        return ticket

    try:
        validar_transicion(ticket.estado, "despachado")
    except TransicionInvalida as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    empresa_id = payload.empresa_id or ticket.empresa_id or 1
    try:
        return repo.update_ticket(
            ticket_id,
            {"estado": "despachado", "empresa_id": empresa_id},
        )
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/{ticket_id}/foto-despues", response_model=Ticket)
async def subir_foto_despues(
    ticket_id: int,
    file: UploadFile = File(...),
    repo: TicketRepository = Depends(get_ticket_repo),
) -> Ticket:
    """Sube la foto del después a Supabase Storage y la asocia al ticket despachado."""
    ticket = _get_ticket_or_404(repo, ticket_id)
    if ticket.estado != "despachado":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Solo se puede subir la foto del después en estado 'despachado' "
                f"(estado actual: '{ticket.estado}')."
            ),
        )

    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato no soportado. Sube una imagen JPG, PNG o WebP.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo de imagen está vacío.",
        )
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="La imagen supera el límite de 10 MB.",
        )

    ext = ALLOWED_IMAGE_TYPES[content_type]
    try:
        foto_url = repo.upload_foto_despues(ticket_id, content, content_type, ext)
        return repo.update_ticket(ticket_id, {"foto_despues_url": foto_url})
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
