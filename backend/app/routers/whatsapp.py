"""Webhook de WhatsApp (Meta WhatsApp Cloud API).

#3: verifica el webhook, valida la firma de Meta, registra el mensaje y responde.
#6 agregará aquí la unión de video + ubicación (reportes_pendientes), Nominatim y la
creación del ticket.

Por qué Meta y no Twilio: el número de prueba de Twilio ("Try out WhatsApp") solo envía
plantillas fijas y no acepta respuestas TwiML, así que no puede contestar ni avisar el
resultado del análisis. Con Cloud API se puede enviar texto libre dentro de las 24 h
siguientes al último mensaje del vecino, también minutos después (cuando termina el análisis).

Configuración en developers.facebook.com → tu app → WhatsApp → Configuración:
  URL de devolución de llamada = https://<túnel>/webhook/whatsapp
  Token de verificación        = WHATSAPP_VERIFY_TOKEN
  Campos del webhook           = messages (Suscribirse)
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response, status

from app.config import settings
from app.services.whatsapp import MetaWhatsAppService, mask_phone

log = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=["whatsapp"])

# --- Modelo mínimo de un mensaje entrante --------------------------------------------


@dataclass(frozen=True)
class MensajeEntrante:
    id: str
    telefono: str  # E.164 (+569...), formato del contrato
    tipo: str  # text | video | location | image | audio | ...
    texto: str = ""
    media_id: str | None = None
    media_tipo: str = ""
    lat: float | None = None
    lng: float | None = None


def telefono_e164(wa_id: str) -> str:
    """'56912345678' (wa_id de Meta) → '+56912345678'."""
    wa_id = wa_id.strip()
    return wa_id if wa_id.startswith("+") else f"+{wa_id}"


def extraer_mensajes(cuerpo: dict[str, Any]) -> list[MensajeEntrante]:
    """Mensajes del payload de Meta. Ignora los avisos de estado (sent/delivered/read)."""
    mensajes = []
    for entrada in cuerpo.get("entry", []):
        for cambio in entrada.get("changes", []):
            for m in cambio.get("value", {}).get("messages", []) or []:
                tipo = m.get("type", "")
                media = m.get(tipo, {}) if tipo in {"video", "image", "audio", "document"} else {}
                ubicacion = m.get("location", {}) if tipo == "location" else {}
                mensajes.append(
                    MensajeEntrante(
                        id=m.get("id", ""),
                        telefono=telefono_e164(m.get("from", "")),
                        tipo=tipo,
                        texto=(m.get("text") or {}).get("body", ""),
                        media_id=media.get("id"),
                        media_tipo=media.get("mime_type", ""),
                        lat=ubicacion.get("latitude"),
                        lng=ubicacion.get("longitude"),
                    )
                )
    return mensajes


# --- Seguridad ----------------------------------------------------------------------


def firma_valida(cuerpo: bytes, firma: str) -> bool:
    """X-Hub-Signature-256 = 'sha256=' + HMAC-SHA256(app secret, cuerpo crudo)."""
    secreto = settings.whatsapp_app_secret
    if not secreto:
        # Sin secreto no se puede validar: solo aceptable en desarrollo local.
        log.warning("WHATSAPP_APP_SECRET vacío: no se valida la firma de Meta")
        return True
    esperado = "sha256=" + hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, firma)


# --- Envío y descarga (transporte en app.services.whatsapp) ----------------------------


def enviar_whatsapp(telefono: str, mensaje: str) -> bool:
    """Texto libre al vecino (válido dentro de las 24 h desde su último mensaje)."""
    return MetaWhatsAppService().enviar_mensaje(telefono, mensaje)["sent"]


def descargar_media(media_id: str) -> tuple[bytes, str]:
    """Video/imagen recibido → (bytes, mime_type). Lo usa #6."""
    return MetaWhatsAppService().descargar_media(media_id)


# --- Endpoints ----------------------------------------------------------------------


@router.get("/whatsapp")
def verificar_webhook(
    modo: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    desafio: str = Query("", alias="hub.challenge"),
) -> Response:
    """Verificación que hace Meta al guardar la URL del webhook."""
    if modo == "subscribe" and settings.whatsapp_verify_token and hmac.compare_digest(token, settings.whatsapp_verify_token):
        return Response(content=desafio, media_type="text/plain")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token de verificación inválido")


def respuesta_para(m: MensajeEntrante) -> str:
    # Respuesta provisoria de #3; #6 la reemplaza por el flujo completo.
    if m.tipo == "video":
        return "✅ Video recibido. Ahora toca 📎 → Ubicación → \"Enviar mi ubicación actual\"."
    if m.tipo == "location" and m.lat is not None and m.lng is not None:
        return f"📍 Ubicación recibida ({m.lat:.5f}, {m.lng:.5f})."
    return "Hola 👋 Soy GuardaRed. Envíanos un video de la rama cerca del cable y tu ubicación."


@router.post("/whatsapp")
async def recibir_whatsapp(request: Request, tareas: BackgroundTasks) -> Response:
    cuerpo = await request.body()
    if not firma_valida(cuerpo, request.headers.get("x-hub-signature-256", "")):
        log.warning("Firma de Meta inválida desde %s", request.client.host if request.client else "?")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Firma inválida")
    try:
        datos = await request.json()
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="JSON inválido")

    for m in extraer_mensajes(datos):
        log.info("WhatsApp de %s: tipo=%s texto=%r media=%s(%s) ubicacion=%s,%s",
                 mask_phone(m.telefono), m.tipo, m.texto[:80], m.media_id, m.media_tipo, m.lat, m.lng)
        # Meta exige un 200 rápido (si no, reintenta): la respuesta sale en segundo plano.
        tareas.add_task(enviar_whatsapp, m.telefono, respuesta_para(m))
    return Response(status_code=status.HTTP_200_OK)
