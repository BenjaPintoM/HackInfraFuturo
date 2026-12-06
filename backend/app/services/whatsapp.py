"""Servicio de mensajes salientes de WhatsApp vía Twilio REST API (httpx)."""

from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx

from app.config import settings
from app.contrato import Ticket

logger = logging.getLogger(__name__)


class WhatsAppNotifier(Protocol):
    def enviar_mensaje(self, to_phone: str, body: str) -> dict[str, Any]: ...

    def notificar_vecino_ticket_creado(self, ticket: Ticket) -> dict[str, Any]: ...

    def notificar_cuadrilla_despacho(
        self,
        ticket: Ticket,
        to_phone: str | None = None,
    ) -> dict[str, Any]: ...

    def notificar_vecino_cierre(self, ticket: Ticket) -> dict[str, Any]: ...

    def notificar_vecino_descartado(
        self,
        ticket: Ticket,
        motivo: str | None = None,
    ) -> dict[str, Any]: ...


def mask_phone(phone: str) -> str:
    """Enmascara un número telefónico para logs (ej. +56912345678 -> +569****5678)."""
    clean = phone.strip()
    prefix = ""
    if clean.startswith("whatsapp:"):
        prefix = "whatsapp:"
        clean = clean[len("whatsapp:") :]
    if len(clean) <= 6:
        return f"{prefix}****"
    return f"{prefix}{clean[:4]}****{clean[-4:]}"


def format_whatsapp_number(phone: str) -> str:
    clean = phone.strip()
    if clean.startswith("whatsapp:"):
        return clean
    return f"whatsapp:{clean}"


def build_tracking_url(ticket_id: int, app_base_url: str | None = None) -> str:
    base = (app_base_url or settings.app_base_url).rstrip("/")
    return f"{base}/ticket/{ticket_id}"


def build_cuadrilla_url(ticket_id: int, app_base_url: str | None = None) -> str:
    base = (app_base_url or settings.app_base_url).rstrip("/")
    return f"{base}/cuadrilla/{ticket_id}"


def build_google_maps_url(lat: float, lng: float) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={lat},{lng}"


def mensaje_vecino_ticket_creado(ticket: Ticket, app_base_url: str | None = None) -> str:
    direccion = ticket.direccion or f"{ticket.lat:.5f}, {ticket.lng:.5f}"
    tracking = build_tracking_url(ticket.id, app_base_url)
    riesgo_txt = f"\nNivel de riesgo: {ticket.riesgo.upper()}" if ticket.riesgo else ""
    return (
        f"GuardaRed — Reporte registrado (Ticket #{ticket.id})\n"
        f"Ubicación: {direccion}{riesgo_txt}\n"
        f"Sigue el estado aquí: {tracking}"
    )


def mensaje_cuadrilla_despacho(ticket: Ticket, app_base_url: str | None = None) -> str:
    direccion = ticket.direccion or f"{ticket.lat:.5f}, {ticket.lng:.5f}"
    riesgo = (ticket.riesgo or "sin dato").upper()
    descripcion = (
        ticket.analisis.descripcion
        if ticket.analisis is not None
        else "Despeje preventivo de ramas cerca del tendido eléctrico"
    )
    maps_url = build_google_maps_url(ticket.lat, ticket.lng)
    cuadrilla_url = build_cuadrilla_url(ticket.id, app_base_url)
    return (
        f"GuardaRed — Nueva orden despachada (Ticket #{ticket.id})\n"
        f"Riesgo: {riesgo}\n"
        f"Dirección: {direccion}\n"
        f"Detalle: {descripcion}\n"
        f"Ruta Google Maps: {maps_url}\n"
        f"Subir foto del después: {cuadrilla_url}"
    )


def mensaje_vecino_cierre(ticket: Ticket, app_base_url: str | None = None) -> str:
    direccion = ticket.direccion or f"{ticket.lat:.5f}, {ticket.lng:.5f}"
    tracking = build_tracking_url(ticket.id, app_base_url)
    return (
        f"GuardaRed — Ticket #{ticket.id} cerrado\n"
        f"La cuadrilla completó y verificó el despeje en {direccion}.\n"
        f"Revisa el respaldo aquí: {tracking}"
    )


def mensaje_vecino_descartado(ticket: Ticket, motivo: str | None = None) -> str:
    razon = (
        motivo
        or (ticket.analisis.descripcion if ticket.analisis is not None else None)
        or "No se distinguen claramente las ramas y el tendido eléctrico."
    )
    return (
        f"GuardaRed — Ticket #{ticket.id} no pudo validarse\n"
        f"Motivo: {razon}\n"
        f"Por favor envía un nuevo video donde se vean claramente las ramas y los cables."
    )


class TwilioWhatsAppService:
    def __init__(
        self,
        account_sid: str | None = None,
        auth_token: str | None = None,
        from_number: str | None = None,
        default_cuadrilla_phone: str | None = None,
        app_base_url: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.account_sid = (
            account_sid if account_sid is not None else settings.twilio_account_sid
        )
        self.auth_token = (
            auth_token if auth_token is not None else settings.twilio_auth_token
        )
        self.from_number = (
            from_number if from_number is not None else settings.twilio_whatsapp_number
        )
        self.default_cuadrilla_phone = (
            default_cuadrilla_phone
            if default_cuadrilla_phone is not None
            else (settings.cuadrilla_whatsapp_phone or settings.jefe_cuadrilla_phone)
        )
        self.app_base_url = (
            app_base_url if app_base_url is not None else settings.app_base_url
        )
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.account_sid and self.auth_token and self.from_number)

    def enviar_mensaje(self, to_phone: str, body: str) -> dict[str, Any]:
        """Envía un mensaje de WhatsApp vía Twilio sin propagar excepciones."""
        masked = mask_phone(to_phone) if to_phone else "(vacío)"
        if not self.is_configured():
            logger.warning("Twilio WhatsApp no configurado; se omite envío a %s.", masked)
            return {"sent": False, "reason": "unconfigured"}
        if not to_phone or not to_phone.strip():
            logger.warning("Teléfono destino vacío; se omite envío de WhatsApp.")
            return {"sent": False, "reason": "missing_recipient"}

        if "localhost" in self.app_base_url or "127.0.0.1" in self.app_base_url:
            logger.warning(
                "APP_BASE_URL apunta a '%s'; los enlaces enviados por WhatsApp no abrirán desde celulares.",
                self.app_base_url,
            )

        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        data = {
            "From": format_whatsapp_number(self.from_number),
            "To": format_whatsapp_number(to_phone),
            "Body": body,
        }
        try:
            resp = httpx.post(
                url,
                data=data,
                auth=(self.account_sid, self.auth_token),
                timeout=self.timeout,
            )
            resp.raise_for_status()
            payload = resp.json() if resp.content else {}
            logger.info("WhatsApp enviado a %s (sid=%s).", masked, payload.get("sid"))
            return {"sent": True, "sid": payload.get("sid"), "response": payload}
        except httpx.HTTPError as exc:
            logger.error("Error enviando WhatsApp a %s: %s", masked, exc)
            return {"sent": False, "reason": str(exc)}

    def notificar_vecino_ticket_creado(self, ticket: Ticket) -> dict[str, Any]:
        return self.enviar_mensaje(
            ticket.reporter_phone,
            mensaje_vecino_ticket_creado(ticket, self.app_base_url),
        )

    def notificar_cuadrilla_despacho(
        self,
        ticket: Ticket,
        to_phone: str | None = None,
    ) -> dict[str, Any]:
        target = to_phone or self.default_cuadrilla_phone
        return self.enviar_mensaje(
            target,
            mensaje_cuadrilla_despacho(ticket, self.app_base_url),
        )

    def notificar_vecino_cierre(self, ticket: Ticket) -> dict[str, Any]:
        return self.enviar_mensaje(
            ticket.reporter_phone,
            mensaje_vecino_cierre(ticket, self.app_base_url),
        )

    def notificar_vecino_descartado(
        self,
        ticket: Ticket,
        motivo: str | None = None,
    ) -> dict[str, Any]:
        return self.enviar_mensaje(
            ticket.reporter_phone,
            mensaje_vecino_descartado(ticket, motivo=motivo),
        )


def get_whatsapp_notifier() -> WhatsAppNotifier:
    return TwilioWhatsAppService()
