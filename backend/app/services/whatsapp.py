"""Servicio de mensajes salientes de WhatsApp (httpx).

Dos transportes con la misma interfaz `WhatsAppNotifier`:
- `MetaWhatsAppService` (por defecto): Meta WhatsApp Cloud API. Texto libre dentro de las
  24 h siguientes al último mensaje del destinatario.
- `TwilioWhatsAppService`: Twilio REST API. Solo sirve con cuenta pagada: la trial
  ("Try out WhatsApp") rechaza el texto libre con 21654 "ContentSid Required".
Se elige con WHATSAPP_PROVIDER.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx

from app.config import settings
from app.contrato import Ticket

logger = logging.getLogger(__name__)

# Límite máximo al descargar media desde Meta Cloud API (videos de WhatsApp: hasta 16 MB).
MAX_MEDIA_BYTES = 16 * 1024 * 1024


class MediaDemasiadoGrandeError(ValueError):
    """El archivo de media de Meta supera el límite de tamaño permitido."""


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


def mensaje_vecino_ticket_creado(
    ticket: Ticket,
    app_base_url: str | None = None,
    *,
    resumen_puntos: str | None = None,
) -> str:
    direccion = ticket.direccion or f"{ticket.lat:.5f}, {ticket.lng:.5f}"
    tracking = build_tracking_url(ticket.id, app_base_url)
    riesgo_txt = f"\nNivel de riesgo: {ticket.riesgo.upper()}" if ticket.riesgo else ""
    puntos_txt = f"\n{resumen_puntos}" if resumen_puntos else ""
    return (
        f"GuardaRed — Reporte registrado (Ticket #{ticket.id})\n"
        f"Ubicación: {direccion}{riesgo_txt}\n"
        f"Sigue el estado aquí: {tracking}{puntos_txt}"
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


def mensaje_vecino_cierre(
    ticket: Ticket,
    app_base_url: str | None = None,
    *,
    resumen_puntos: str | None = None,
) -> str:
    direccion = ticket.direccion or f"{ticket.lat:.5f}, {ticket.lng:.5f}"
    tracking = build_tracking_url(ticket.id, app_base_url)
    puntos_txt = f"\n{resumen_puntos}" if resumen_puntos else ""
    return (
        f"GuardaRed — Ticket #{ticket.id} cerrado\n"
        f"La cuadrilla completó y verificó el despeje en {direccion}.\n"
        f"Revisa el respaldo aquí: {tracking}{puntos_txt}"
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


class _ServicioWhatsApp:
    """Mensajes de negocio comunes; cada subclase implementa `enviar_mensaje`."""

    app_base_url: str
    default_cuadrilla_phone: str

    def enviar_mensaje(self, to_phone: str, body: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def _advertir_localhost(self) -> None:
        if "localhost" in self.app_base_url or "127.0.0.1" in self.app_base_url:
            logger.warning(
                "APP_BASE_URL apunta a '%s'; los enlaces enviados por WhatsApp no abrirán desde celulares.",
                self.app_base_url,
            )

    def notificar_vecino_ticket_creado(
        self,
        ticket: Ticket,
        *,
        resumen_puntos: str | None = None,
    ) -> dict[str, Any]:
        return self.enviar_mensaje(
            ticket.reporter_phone,
            mensaje_vecino_ticket_creado(
                ticket,
                self.app_base_url,
                resumen_puntos=resumen_puntos,
            ),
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

    def notificar_vecino_cierre(
        self,
        ticket: Ticket,
        *,
        resumen_puntos: str | None = None,
    ) -> dict[str, Any]:
        return self.enviar_mensaje(
            ticket.reporter_phone,
            mensaje_vecino_cierre(
                ticket,
                self.app_base_url,
                resumen_puntos=resumen_puntos,
            ),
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

    def enviar_documento(
        self,
        to_phone: str,
        document_url: str,
        filename: str,
        caption: str = "",
    ) -> dict[str, Any]:
        texto = f"{caption}\n{document_url}".strip() if caption else document_url
        return self.enviar_mensaje(to_phone, texto)

    def notificar_vecino_oficio(self, ticket: Ticket) -> dict[str, Any]:
        if not ticket.oficio_url:
            return {"sent": False, "reason": "missing_oficio"}
        return self.enviar_documento(
            ticket.reporter_phone,
            ticket.oficio_url,
            filename=f"oficio-guardared-{ticket.id}.pdf",
            caption=f"Oficio de respaldo — Ticket #{ticket.id}",
        )


class TwilioWhatsAppService(_ServicioWhatsApp):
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

        self._advertir_localhost()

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


class MetaWhatsAppService(_ServicioWhatsApp):
    URL_GRAPH = "https://graph.facebook.com"

    def __init__(
        self,
        token: str | None = None,
        phone_number_id: str | None = None,
        graph_version: str | None = None,
        default_cuadrilla_phone: str | None = None,
        app_base_url: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.token = token if token is not None else settings.whatsapp_token
        self.phone_number_id = (
            phone_number_id if phone_number_id is not None else settings.whatsapp_phone_number_id
        )
        self.graph_version = graph_version or settings.whatsapp_graph_version
        self.default_cuadrilla_phone = (
            default_cuadrilla_phone
            if default_cuadrilla_phone is not None
            else (settings.cuadrilla_whatsapp_phone or settings.jefe_cuadrilla_phone)
        )
        self.app_base_url = app_base_url if app_base_url is not None else settings.app_base_url
        self.timeout = timeout

    def _url(self, ruta: str) -> str:
        return f"{self.URL_GRAPH}/{self.graph_version}/{ruta}"

    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def is_configured(self) -> bool:
        return bool(self.token and self.phone_number_id)

    def enviar_mensaje(self, to_phone: str, body: str) -> dict[str, Any]:
        """Envía texto libre vía Cloud API sin propagar excepciones."""
        masked = mask_phone(to_phone) if to_phone else "(vacío)"
        if not self.is_configured():
            logger.warning("Meta WhatsApp no configurado; se omite envío a %s.", masked)
            return {"sent": False, "reason": "unconfigured"}
        if not to_phone or not to_phone.strip():
            logger.warning("Teléfono destino vacío; se omite envío de WhatsApp.")
            return {"sent": False, "reason": "missing_recipient"}
        self._advertir_localhost()

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_phone.strip().removeprefix("whatsapp:").removeprefix("+"),
            "type": "text",
            "text": {"body": body, "preview_url": False},
        }
        try:
            resp = httpx.post(
                self._url(f"{self.phone_number_id}/messages"),
                json=payload,
                headers=self._auth(),
                timeout=self.timeout,
            )
            if resp.is_error:
                # p. ej. 131047: pasaron más de 24 h desde el último mensaje del destinatario;
                # 131030: el número no está en la lista de destinatarios del número de prueba.
                logger.error("Meta rechazó el WhatsApp a %s: HTTP %s %s", masked, resp.status_code, resp.text[:300])
                return {"sent": False, "reason": f"HTTP {resp.status_code}", "response": resp.text[:300]}
            data = resp.json() if resp.content else {}
            wamid = (data.get("messages") or [{}])[0].get("id")
            logger.info("WhatsApp enviado a %s (id=%s).", masked, wamid)
            return {"sent": True, "sid": wamid, "response": data}
        except httpx.HTTPError as exc:
            logger.error("Error enviando WhatsApp a %s: %s", masked, exc)
            return {"sent": False, "reason": str(exc)}

    def enviar_documento(
        self,
        to_phone: str,
        document_url: str,
        filename: str,
        caption: str = "",
    ) -> dict[str, Any]:
        """Envía un PDF/documento vía Meta Cloud API (`type: document`) sin propagar excepciones."""
        masked = mask_phone(to_phone) if to_phone else "(vacío)"
        if not self.is_configured():
            logger.warning("Meta WhatsApp no configurado; se omite envío de documento a %s.", masked)
            return {"sent": False, "reason": "unconfigured"}
        if not to_phone or not to_phone.strip():
            logger.warning("Teléfono destino vacío; se omite envío de documento.")
            return {"sent": False, "reason": "missing_recipient"}

        document: dict[str, str] = {
            "link": document_url,
            "filename": filename,
        }
        if caption:
            document["caption"] = caption

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_phone.strip().removeprefix("whatsapp:").removeprefix("+"),
            "type": "document",
            "document": document,
        }
        try:
            resp = httpx.post(
                self._url(f"{self.phone_number_id}/messages"),
                json=payload,
                headers=self._auth(),
                timeout=self.timeout,
            )
            if resp.is_error:
                logger.error(
                    "Meta rechazó el documento a %s: HTTP %s %s",
                    masked,
                    resp.status_code,
                    resp.text[:300],
                )
                return {
                    "sent": False,
                    "reason": f"HTTP {resp.status_code}",
                    "response": resp.text[:300],
                }
            data = resp.json() if resp.content else {}
            wamid = (data.get("messages") or [{}])[0].get("id")
            logger.info("Documento WhatsApp enviado a %s (id=%s).", masked, wamid)
            return {"sent": True, "sid": wamid, "response": data}
        except httpx.HTTPError as exc:
            logger.error("Error enviando documento WhatsApp a %s: %s", masked, exc)
            return {"sent": False, "reason": str(exc)}

    def descargar_media(
        self,
        media_id: str,
        *,
        max_bytes: int = MAX_MEDIA_BYTES,
    ) -> tuple[bytes, str]:
        """Descarga un video/imagen recibido respetando `max_bytes`. Devuelve (bytes, mime_type).

        Meta entrega primero una URL temporal (≈5 min) que también exige el token.
        Lanza `MediaDemasiadoGrandeError` si el tamaño informado o descargado supera `max_bytes`.
        """
        with httpx.Client(timeout=60, follow_redirects=True, headers=self._auth()) as cliente:
            meta = cliente.get(self._url(media_id))
            meta.raise_for_status()
            info = meta.json()

            file_size_raw = info.get("file_size")
            if isinstance(file_size_raw, int) and not isinstance(file_size_raw, bool):
                if file_size_raw > max_bytes:
                    raise MediaDemasiadoGrandeError(
                        f"El archivo supera el límite de {max_bytes // (1024 * 1024)} MB "
                        f"({file_size_raw} bytes)."
                    )
            elif isinstance(file_size_raw, str) and file_size_raw.isdigit():
                if int(file_size_raw) > max_bytes:
                    raise MediaDemasiadoGrandeError(
                        f"El archivo supera el límite de {max_bytes // (1024 * 1024)} MB "
                        f"({file_size_raw} bytes)."
                    )

            with cliente.stream("GET", info["url"]) as archivo:
                archivo.raise_for_status()
                content_length = archivo.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                    raise MediaDemasiadoGrandeError(
                        f"El archivo supera el límite de {max_bytes // (1024 * 1024)} MB "
                        f"({content_length} bytes)."
                    )

                datos = bytearray()
                for chunk in archivo.iter_bytes():
                    datos.extend(chunk)
                    if len(datos) > max_bytes:
                        raise MediaDemasiadoGrandeError(
                            f"El archivo supera el límite de {max_bytes // (1024 * 1024)} MB."
                        )

            return bytes(datos), info.get("mime_type", "")


def get_whatsapp_notifier() -> WhatsAppNotifier:
    if settings.whatsapp_provider.strip().lower() == "twilio":
        return TwilioWhatsAppService()
    return MetaWhatsAppService()
