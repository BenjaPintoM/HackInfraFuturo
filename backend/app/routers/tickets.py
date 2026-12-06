"""Endpoints REST de tickets para el frontend, el agente de voz y la cuadrilla."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.contrato import Ticket, TicketPublico, TransicionInvalida, validar_transicion
from app.ia import prefiltro
from app.services.cierre import verificar_y_cerrar
from app.services.elevenlabs import (
    ElevenLabsAPIError,
    ElevenLabsConfigError,
    VoiceDispatcher,
    get_voice_dispatcher,
)
from app.services.gamificacion import (
    GamificacionService,
    get_gamificacion_service_opcional,
)
from app.services.ingesta_whatsapp import analizar_ticket, obtener_media_id_ticket
from app.services.oficio import ErrorOficio, OficioNoEmitible, emitir_oficio
from app.services.reportes import ReportesRepo, get_reportes_repo
from app.services.sesion import Usuario, requiere
from app.services.supabase_client import (
    ConcurrentStateError,
    SupabaseAPIError,
    SupabaseConfigError,
    TicketRepository,
    get_ticket_repo,
)
from app.services.whatsapp import WhatsAppNotifier, get_whatsapp_notifier

router = APIRouter(prefix="/api/tickets", tags=["tickets"])

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB


class AceptarOrdenRequest(BaseModel):
    aceptado: bool = True
    empresa_id: int | None = Field(default=None, ge=1)


def _detect_image_format(data: bytes) -> tuple[str, str] | None:
    """Detecta el formato real de imagen a partir de sus magic bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", "jpg")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image/png", "png")
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image/webp", "webp")
    return None


def _get_ticket_or_404(repo: TicketRepository, ticket_id: int) -> Ticket:
    try:
        ticket = repo.get_ticket(ticket_id)
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No encontramos el ticket #{ticket_id}.",
        )
    return ticket


def _get_reportes_repo_dep() -> ReportesRepo:
    try:
        return get_reportes_repo()
    except SupabaseConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def get_analizador_ticket() -> Callable[..., None]:
    return analizar_ticket


@router.get("/{ticket_id}/publico", response_model=TicketPublico)
def obtener_ticket_publico(
    ticket_id: int,
    repo: TicketRepository = Depends(get_ticket_repo),
    gamificacion: GamificacionService | None = Depends(get_gamificacion_service_opcional),
) -> TicketPublico:
    """Devuelve la vista pública del ticket (sin teléfono ni análisis interno)."""
    ticket = _get_ticket_or_404(repo, ticket_id)
    puntos_otorgados: int | None = None
    if gamificacion is not None:
        try:
            puntos = gamificacion.puntos_ticket(ticket.id)
            puntos_otorgados = puntos if puntos > 0 else None
        except Exception:
            puntos_otorgados = None
    return ticket.a_publico(puntos_otorgados=puntos_otorgados)


@router.post("/{ticket_id}/aprobar", response_model=Ticket)
def aprobar_despacho(
    ticket_id: int,
    background_tasks: BackgroundTasks,
    usuario: Usuario | None = Depends(requiere("admin_municipal", "inspector_municipal")),
    repo: TicketRepository = Depends(get_ticket_repo),
    voice: VoiceDispatcher = Depends(get_voice_dispatcher),
) -> Ticket:
    """Aprueba el despacho municipal (`analizado` → `aprobado`) y dispara la llamada de voz.

    Exige la sesión de Supabase de un usuario municipal de la comuna del ticket (#58).
    """
    ticket = _get_ticket_or_404(repo, ticket_id)
    if (
        usuario is not None
        and usuario.comuna_id is not None
        and ticket.comuna_id is not None
        and usuario.comuna_id != ticket.comuna_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puedes aprobar despachos de tu comuna.",
        )
    try:
        validar_transicion(ticket.estado, "aprobado")
    except TransicionInvalida as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    try:
        updated = repo.update_ticket(
            ticket_id,
            {"estado": "aprobado"},
            expected_estado=ticket.estado,
        )
    except ConcurrentStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    background_tasks.add_task(voice.disparar_llamada_despacho, updated)
    return updated


@router.post("/{ticket_id}/llamar")
def reintentar_llamada_despacho(
    ticket_id: int,
    _usuario: Usuario | None = Depends(requiere("admin_municipal", "inspector_municipal")),
    repo: TicketRepository = Depends(get_ticket_repo),
    voice: VoiceDispatcher = Depends(get_voice_dispatcher),
) -> dict[str, object]:
    """Reintenta la llamada saliente de ElevenLabs para un ticket en estado `aprobado`.

    Acepta `X-Tool-Secret` o la sesión de Supabase de un rol municipal (botón del dashboard, #51).
    """
    ticket = _get_ticket_or_404(repo, ticket_id)
    if ticket.estado != "aprobado":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Solo se puede llamar para tickets en estado 'aprobado' "
                f"(estado actual: '{ticket.estado}')."
            ),
        )
    result = voice.disparar_llamada_despacho(ticket)
    return {"ticket_id": ticket.id, **result}


@router.post("/{ticket_id}/voz-sesion")
def crear_sesion_voz_web(
    ticket_id: int,
    _usuario: Usuario | None = Depends(requiere("admin_municipal", "inspector_municipal")),
    repo: TicketRepository = Depends(get_ticket_repo),
    voice: VoiceDispatcher = Depends(get_voice_dispatcher),
) -> dict[str, object]:
    """Entrega un signed URL de ElevenLabs + variables dinámicas para llamar desde /web (0 Twilio)."""
    ticket = _get_ticket_or_404(repo, ticket_id)
    if ticket.estado != "aprobado":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Solo se puede iniciar la llamada de voz en estado 'aprobado' "
                f"(estado actual: '{ticket.estado}')."
            ),
        )
    try:
        sesion = voice.obtener_sesion_web(ticket)
    except ElevenLabsConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ElevenLabsAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return {"ticket_id": ticket.id, **sesion}


@router.post("/{ticket_id}/aceptar-orden", response_model=Ticket)
def aceptar_orden(
    ticket_id: int,
    background_tasks: BackgroundTasks,
    body: AceptarOrdenRequest | None = None,
    usuario: Usuario | None = Depends(requiere("jefe_cuadrilla")),
    repo: TicketRepository = Depends(get_ticket_repo),
    whatsapp: WhatsAppNotifier = Depends(get_whatsapp_notifier),
) -> Ticket:
    """Registra la respuesta del jefe de cuadrilla.

    La usa la tool `aceptar_orden` de ElevenLabs (`X-Tool-Secret`) y, como respaldo si la
    llamada falla (#51), el botón "Aceptar orden" de la vista de cuadrilla con la sesión de
    Supabase de un `jefe_cuadrilla`; en ese caso la empresa es la de su perfil.

    Si `aceptado=True`, pasa de `aprobado` a `despachado`, asigna `empresa_id` y
    envía por WhatsApp la orden con ruta a Google Maps a la cuadrilla.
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

    empresa_id = payload.empresa_id or ticket.empresa_id
    if usuario is not None and usuario.empresa_id is not None:
        if payload.empresa_id is not None and payload.empresa_id != usuario.empresa_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo puedes aceptar órdenes para tu propia empresa.",
            )
        empresa_id = usuario.empresa_id
    if empresa_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Debes indicar `empresa_id` al aceptar una orden sin empresa asignada.",
        )

    try:
        updated = repo.update_ticket(
            ticket_id,
            {"estado": "despachado", "empresa_id": empresa_id},
            expected_estado=ticket.estado,
        )
    except ConcurrentStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    background_tasks.add_task(whatsapp.notificar_cuadrilla_despacho, updated)
    return updated


@router.post("/{ticket_id}/oficio", response_model=Ticket)
def regenerar_oficio(
    ticket_id: int,
    _usuario: Usuario | None = Depends(requiere("admin_municipal")),
    repo: TicketRepository = Depends(get_ticket_repo),
) -> Ticket:
    """(Re)genera el oficio PDF de un ticket `cerrado` y devuelve el ticket con `oficio_url`.

    El oficio se emite solo al cerrar el ticket; esto sirve para reintentar si aquello falló
    o para regenerarlo tras cambiar la plantilla.
    """
    _get_ticket_or_404(repo, ticket_id)
    try:
        return emitir_oficio(ticket_id, repo=repo)
    except OficioNoEmitible as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ErrorOficio as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/{ticket_id}/foto-despues", response_model=Ticket)
def subir_foto_despues(
    ticket_id: int,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    usuario: Usuario | None = Depends(requiere("jefe_cuadrilla", "operario_poda")),
    repo: TicketRepository = Depends(get_ticket_repo),
    whatsapp: WhatsAppNotifier = Depends(get_whatsapp_notifier),
) -> Ticket:
    """Sube la foto del después a Supabase Storage y programa su verificación de despeje.

    Exige la sesión de Supabase de una cuadrilla de la empresa asignada al ticket (#58).
    """
    ticket = _get_ticket_or_404(repo, ticket_id)
    if (
        usuario is not None
        and usuario.empresa_id is not None
        and ticket.empresa_id is not None
        and usuario.empresa_id != ticket.empresa_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puedes subir fotos de órdenes asignadas a tu empresa.",
        )
    if ticket.estado != "despachado":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Solo se puede subir la foto del después en estado 'despachado' "
                f"(estado actual: '{ticket.estado}')."
            ),
        )

    content = file.file.read(MAX_IMAGE_BYTES + 1)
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

    detected = _detect_image_format(content)
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Archivo inválido. Sube una imagen real en formato JPG, PNG o WebP.",
        )

    # Filtro previo (app.ia.prefiltro): una foto inservible o inadecuada no se guarda ni se verifica.
    problema = prefiltro.revisar_calidad(content, "foto")
    if problema is not None:
        raise HTTPException(status_code=422, detail=problema.mensaje)
    revision = prefiltro.revisar_contenido([content], "foto")
    if revision is not None and not revision.apta:
        raise HTTPException(status_code=422, detail=revision.mensaje("foto"))

    content_type, ext = detected
    try:
        foto_url = repo.upload_foto_despues(ticket_id, content, content_type, ext)
        updated = repo.update_ticket(
            ticket_id,
            {"foto_despues_url": foto_url, "verificacion": None},
            expected_estado="despachado",
        )
    except ConcurrentStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    background_tasks.add_task(verificar_y_cerrar, ticket_id, repo=repo, whatsapp=whatsapp)
    return updated


@router.post("/{ticket_id}/analizar", status_code=status.HTTP_202_ACCEPTED)
def reintentar_analisis(
    ticket_id: int,
    background_tasks: BackgroundTasks,
    _usuario: Usuario | None = Depends(requiere("admin_municipal", "inspector_municipal")),
    repo: TicketRepository = Depends(get_ticket_repo),
    reportes: ReportesRepo = Depends(_get_reportes_repo_dep),
    analizador: Callable[..., None] = Depends(get_analizador_ticket),
) -> dict[str, object]:
    """Reintenta el pipeline de visión y clima para un ticket atascado en `recibido` (#59)."""
    ticket = _get_ticket_or_404(repo, ticket_id)
    if ticket.estado != "recibido":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Solo se puede reintentar el análisis para tickets en estado 'recibido' "
                f"(estado actual: '{ticket.estado}')."
            ),
        )

    try:
        media_id = obtener_media_id_ticket(reportes, ticket_id)
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    if not media_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No hay un video disponible para reintentar el análisis de este ticket "
                "(puede haber expirado o no haber llegado por WhatsApp)."
            ),
        )

    background_tasks.add_task(
        analizador,
        ticket,
        media_id,
        reportes=reportes,
        notificar_demora=False,
    )
    return {"ticket_id": ticket.id, "queued": True, "estado": ticket.estado}
