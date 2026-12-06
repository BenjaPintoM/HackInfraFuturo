"""Ingesta de reportes por WhatsApp (#6): une video + ubicación y crea el ticket.

Flujo (README 6.1):
- El vecino envía un video y su ubicación, en cualquier orden, en mensajes separados.
- Se guardan en reportes_pendientes (uno por teléfono, vence a los 10 minutos).
- La ubicación se confirma con una dirección legible (Nominatim). Si no puede compartirla,
  puede escribir la dirección y se geocodifica.
- Con los dos datos se crea el ticket ('recibido'), se borra el pendiente y se analiza el
  video en segundo plano; el resultado le llega al vecino por app.services.whatsapp.
"""

from __future__ import annotations

import logging
import re
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.contrato import Ticket
from app.services import geocodificacion
from app.services.gamificacion import GamificacionService
from app.services.geocodificacion import Lugar
from app.services.reportes import Pendiente, ReportesRepo, get_reportes_repo
from app.services.whatsapp import MediaDemasiadoGrandeError, mask_phone

log = logging.getLogger(__name__)

PREFIJO_MEDIA = "wa-media:"
PREFIJO_CLAVE_TICKET = "ticket:"
TTL_VIDEO_TICKET_DIAS = 30

COMO_UBICACION = '📎 → Ubicación → "Enviar mi ubicación actual"'
MSG_BIENVENIDA = (
    "Hola 👋 Soy GuardaRed. Para reportar una rama cerca del tendido eléctrico envía:\n"
    "1️⃣ Un video corto donde se vean la rama y el cable.\n"
    f"2️⃣ Tu ubicación ({COMO_UBICACION}).\n"
    "Puedes enviarlos en cualquier orden."
)
MSG_FALTA_UBICACION = f"✅ Video recibido. Ahora envía tu ubicación: {COMO_UBICACION}.\nSi no puedes, escribe la dirección (calle, número y comuna)."
MSG_FALTA_VIDEO = "📍 Recibido: {direccion}.\nAhora envía un video corto donde se vean la rama y el cable."
MSG_ANALIZANDO = "📍 Recibido: {direccion}.\n🔎 Analizando tu reporte (Ticket #{id})… Te avisamos por aquí en unos minutos."
MSG_DIRECCION_NO_ENCONTRADA = (
    "No encontré esa dirección 🤔. Envía tu ubicación ({como}) o escribe calle, número y comuna "
    '(ej. "Los Aromos 1234, Temuco").'
).format(como=COMO_UBICACION)
MSG_SOLO_VIDEO = "Necesitamos un *video* (no foto ni audio) donde se vean la rama y el cable. 🎥"
MSG_VENCIDO = "⌛ Tu reporte anterior venció (pasaron más de 10 minutos). Empecemos de nuevo."
MSG_ERROR = "Tuvimos un problema registrando tu reporte 😓. Por favor inténtalo de nuevo en unos minutos."
MSG_ANALISIS_DEMORADO = (
    "Recibimos tu reporte (Ticket #{id}) ✅. El análisis está tardando más de lo normal; "
    "un inspector lo revisará igual y te avisaremos por aquí."
)
MSG_VIDEO_MUY_GRANDE = (
    "Recibimos tu reporte (Ticket #{id}), pero el video supera el tamaño máximo permitido (16 MB). "
    "Por favor envía un video más corto."
)
MSG_ALIAS_AYUDA = 'Escribe *ALIAS* seguido de tu nombre para el ranking, por ejemplo: ALIAS Vecina Sol'
MSG_GAMIFICACION_NO_DISPONIBLE = (
    "El resumen de puntos no está disponible en este momento. Intenta nuevamente en unos minutos."
)

_RE_CMD_PUNTOS = re.compile(r"^puntos[!?.¡¿\s]*$", re.IGNORECASE)
_RE_CMD_ALIAS = re.compile(r"^alias(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)


def clave_video_ticket(ticket_id: int) -> str:
    """Clave sintética en `reportes_pendientes` para guardar la referencia del video de un ticket."""
    return f"{PREFIJO_CLAVE_TICKET}{ticket_id}"


def guardar_video_ticket(repo: ReportesRepo, ticket_id: int, media_id: str) -> None:
    """Persiste `wa-media:<id>` (30 días, retención de Meta) para reintentos de análisis (#59)."""
    expira = (datetime.now(timezone.utc) + timedelta(days=TTL_VIDEO_TICKET_DIAS)).isoformat()
    repo.guardar(
        clave_video_ticket(ticket_id),
        {"video_url": PREFIJO_MEDIA + media_id, "expires_at": expira},
    )


def obtener_media_id_ticket(repo: ReportesRepo, ticket_id: int) -> str | None:
    """Recupera el `media_id` de Meta guardado para un ticket en `recibido`, si sigue vigente."""
    registro = repo.obtener(clave_video_ticket(ticket_id))
    if registro is None or registro.vencido() or not registro.video_url:
        return None
    media_id = registro.video_url.removeprefix(PREFIJO_MEDIA).strip()
    return media_id or None


def borrar_video_ticket(repo: ReportesRepo, ticket_id: int) -> None:
    """Elimina la referencia de video tras completar el análisis (best-effort)."""
    try:
        repo.borrar(clave_video_ticket(ticket_id))
    except Exception:
        log.warning("No se pudo limpiar la referencia de video del ticket #%s", ticket_id)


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


def parece_direccion(texto: str) -> bool:
    """'Los Aromos 1234, Temuco' o 'Los Aromos con Pedro de Valdivia' sí; 'hola' no."""
    t = texto.strip()
    return len(t) >= 6 and (bool(re.search(r"\d", t)) or bool(re.search(r"\s(con|esquina|y)\s", t, re.I)))


def _coordenadas(lat: float, lng: float) -> str:
    return f"{lat:.5f}, {lng:.5f}"


class Ingesta:
    def __init__(
        self,
        repo: ReportesRepo,
        responder: Callable[[str, str], Any],
        *,
        geo_inversa: Callable[[float, float], Lugar | None] = geocodificacion.direccion_desde_coordenadas,
        geo_buscar: Callable[[str], Lugar | None] = geocodificacion.buscar_direccion,
        analizar: Callable[[Ticket, str], None] | None = None,
        comuna_id: int | None = None,
        gamificacion: GamificacionService | None = None,
    ) -> None:
        self.repo = repo
        self.responder = responder
        self.geo_inversa = geo_inversa
        self.geo_buscar = geo_buscar
        self.analizar = analizar or analizar_ticket
        self.comuna_id = comuna_id if comuna_id is not None else settings.comuna_id_por_defecto
        self.gamificacion = gamificacion

    # --- entrada ---

    def _manejar_comando_gamificacion(self, m: MensajeEntrante) -> bool:
        """Procesa comandos PUNTOS y ALIAS <nombre> sin alterar reportes pendientes."""
        if m.tipo != "text":
            return False
        texto = m.texto.strip()
        if not texto:
            return False

        if _RE_CMD_PUNTOS.match(texto):
            if self.gamificacion is None:
                self.responder(m.telefono, MSG_GAMIFICACION_NO_DISPONIBLE)
                return True
            try:
                self.responder(m.telefono, self.gamificacion.obtener_resumen_whatsapp(m.telefono))
            except Exception:
                log.exception("Error respondiendo PUNTOS a %s", mask_phone(m.telefono))
                self.responder(m.telefono, MSG_GAMIFICACION_NO_DISPONIBLE)
            return True

        match_alias = _RE_CMD_ALIAS.match(texto)
        if match_alias:
            nuevo_alias = (match_alias.group(1) or "").strip()
            if not nuevo_alias:
                self.responder(m.telefono, MSG_ALIAS_AYUDA)
                return True
            if self.gamificacion is None:
                self.responder(m.telefono, MSG_GAMIFICACION_NO_DISPONIBLE)
                return True
            try:
                self.responder(
                    m.telefono,
                    self.gamificacion.cambiar_alias_whatsapp(m.telefono, nuevo_alias),
                )
            except Exception:
                log.exception("Error respondiendo ALIAS a %s", mask_phone(m.telefono))
                self.responder(m.telefono, MSG_GAMIFICACION_NO_DISPONIBLE)
            return True

        return False

    def manejar(self, m: MensajeEntrante) -> None:
        """Procesa un mensaje. Nunca lanza: ante un error avisa al vecino y lo registra."""
        try:
            with _candado(m.telefono):
                if self._manejar_comando_gamificacion(m):
                    return
                listo = self._unir(m)
        except Exception:
            log.exception("Error procesando WhatsApp de %s", mask_phone(m.telefono))
            self.responder(m.telefono, MSG_ERROR)
            return
        if listo is not None:  # fuera del candado: el análisis tarda
            ticket, media_id = listo
            self.analizar(ticket, media_id)

    # --- unión video + ubicación ---

    def _unir(self, m: MensajeEntrante) -> tuple[Ticket, str] | None:
        pendiente = self.repo.obtener(m.telefono)
        aviso = ""
        if pendiente is not None and pendiente.vencido():
            self.repo.borrar(m.telefono)
            pendiente, aviso = None, MSG_VENCIDO + "\n\n"

        campos: dict[str, Any] = {}
        if m.tipo == "video" and m.media_id:
            campos["video_url"] = PREFIJO_MEDIA + m.media_id
        elif m.tipo == "location" and m.lat is not None and m.lng is not None:
            lugar = self.geo_inversa(m.lat, m.lng)
            campos.update(lat=m.lat, lng=m.lng, direccion=lugar.direccion if lugar else _coordenadas(m.lat, m.lng))
        elif m.tipo == "text" and parece_direccion(m.texto) and not (pendiente and pendiente.tiene_ubicacion):
            lugar = self.geo_buscar(m.texto)
            if lugar is None:
                self.responder(m.telefono, aviso + MSG_DIRECCION_NO_ENCONTRADA)
                return None
            campos.update(lat=lugar.lat, lng=lugar.lng, direccion=lugar.direccion)
        elif m.tipo in {"image", "audio", "document", "sticker"}:
            self.responder(m.telefono, aviso + MSG_SOLO_VIDEO)
            return None
        else:
            self.responder(m.telefono, aviso + self._recordatorio(pendiente))
            return None

        pendiente = self.repo.guardar(m.telefono, campos)
        if not (pendiente.tiene_video and pendiente.tiene_ubicacion):
            self.responder(m.telefono, aviso + self._recordatorio(pendiente))
            return None

        media_id = (pendiente.video_url or "").removeprefix(PREFIJO_MEDIA)
        ticket = self.repo.crear_ticket({
            "reporter_phone": m.telefono,
            "lat": pendiente.lat,
            "lng": pendiente.lng,
            "direccion": pendiente.direccion,
            "comuna_id": self.comuna_id,
            "estado": "recibido",
        })
        self.repo.borrar(m.telefono)
        if media_id:
            try:
                guardar_video_ticket(self.repo, ticket.id, media_id)
            except Exception:
                log.warning(
                    "No se pudo guardar referencia de video para reintentos del ticket #%s",
                    ticket.id,
                )
        log.info("Ticket #%s creado desde WhatsApp de %s", ticket.id, mask_phone(m.telefono))
        direccion = pendiente.direccion or _coordenadas(ticket.lat, ticket.lng)
        self.responder(m.telefono, aviso + MSG_ANALIZANDO.format(direccion=direccion, id=ticket.id))
        return ticket, media_id

    @staticmethod
    def _recordatorio(p: Pendiente | None) -> str:
        if p is not None and p.tiene_video and not p.tiene_ubicacion:
            return MSG_FALTA_UBICACION
        if p is not None and p.tiene_ubicacion and not p.tiene_video:
            return MSG_FALTA_VIDEO.format(direccion=p.direccion or _coordenadas(p.lat, p.lng))  # type: ignore[arg-type]
        return MSG_BIENVENIDA


# Un candado por teléfono: video y ubicación suelen llegar con 1-2 s de diferencia y se
# procesan en hilos distintos; sin esto, ambos leerían "pendiente vacío" y nunca se unirían.
_candados: dict[str, threading.Lock] = {}
_candados_lock = threading.Lock()


def _candado(telefono: str) -> threading.Lock:
    with _candados_lock:
        return _candados.setdefault(telefono, threading.Lock())


# --- análisis en segundo plano ---


def analizar_ticket(
    ticket: Ticket,
    media_id: str,
    *,
    reportes: ReportesRepo | None = None,
    notificar_demora: bool = True,
) -> None:
    """Descarga el video de WhatsApp y corre el pipeline. El pipeline notifica al vecino."""
    from app.ia import pipeline
    from app.services.whatsapp import MetaWhatsAppService

    wa = MetaWhatsAppService()
    try:
        video, mime = wa.descargar_media(media_id)
        sufijo = ".mp4" if "mp4" in mime or not mime else "." + mime.rsplit("/", 1)[-1]
        with tempfile.TemporaryDirectory(prefix="guardared-") as carpeta:
            ruta = Path(carpeta) / f"ticket-{ticket.id}{sufijo}"
            ruta.write_bytes(video)
            pipeline.procesar_ticket(pipeline.crear_cliente_supabase(), ticket.id, ruta, ticket.lat, ticket.lng)
    except MediaDemasiadoGrandeError:
        log.warning("Video del ticket #%s supera el límite de tamaño permitido", ticket.id)
        if notificar_demora:
            wa.enviar_mensaje(ticket.reporter_phone, MSG_VIDEO_MUY_GRANDE.format(id=ticket.id))
        return
    except Exception:
        # Falla nuestra o de un servicio (IA sin saldo, clima caído, video expirado): el
        # ticket queda 'recibido' con su referencia guardada para revisión manual o reintento.
        log.exception("No se pudo analizar el ticket #%s", ticket.id)
        if notificar_demora:
            wa.enviar_mensaje(ticket.reporter_phone, MSG_ANALISIS_DEMORADO.format(id=ticket.id))
        return

    try:
        repo_video = reportes if reportes is not None else get_reportes_repo()
    except Exception:
        return
    borrar_video_ticket(repo_video, ticket.id)
