"""Renderizado del oficio PDF de respaldo legal de poda preventiva (#15).

Transforma los datos estructurados de un ticket en un documento HTML formal
chileno y lo convierte a PDF mediante xhtml2pdf, sin dependencias de red ni
del locale del sistema operativo.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader
from PIL import Image, ImageOps
from xhtml2pdf import pisa

from app.contrato import EstadoTicket, Follaje, Jurisdiccion, NivelRiesgo, Ticket, TipoLinea
from app.ia.riesgo import DESCRIPCION_CONTACTO, ETIQUETAS_NIVEL, explicar_riesgo

ZONA_CHILE = ZoneInfo("America/Santiago")

MESES_ES: tuple[str, ...] = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

ETIQUETAS_TIPO_LINEA: dict[TipoLinea, str] = {
    "media_tension": "Media tensión",
    "baja_tension": "Baja tensión",
    "telecomunicaciones": "Telecomunicaciones",
    "desconocida": "No determinada",
}

ETIQUETAS_FOLLAJE: dict[Follaje, str] = {
    "denso": "Denso",
    "moderado": "Moderado",
    "ralo": "Ralo",
}

ETIQUETAS_JURISDICCION: dict[Jurisdiccion, str] = {
    "municipal": "Municipal",
    "electrica": "Empresa eléctrica",
}

ETIQUETAS_ESTADO: dict[EstadoTicket, str] = {
    "recibido": "RECIBIDO",
    "analizado": "ANALIZADO",
    "aprobado": "APROBADO",
    "despachado": "DESPACHADO",
    "cerrado": "CERRADO",
    "descartado": "DESCARTADO",
}

CLASES_RIESGO: dict[NivelRiesgo, str] = {
    "bajo": "riesgo-bajo",
    "medio": "riesgo-medio",
    "critico": "riesgo-critico",
}

_DIR_PLANTILLAS = Path(__file__).resolve().parents[1] / "templates"
_ENTORNO_JINJA = Environment(
    loader=FileSystemLoader(str(_DIR_PLANTILLAS)),
    autoescape=True,
)
_PLANTILLA_OFICIO = "oficio.html"


class ErrorPDF(RuntimeError):
    """Error al renderizar el oficio HTML a documento PDF."""


@dataclass(frozen=True)
class DatosOficio:
    """Insumos necesarios para renderizar el oficio de respaldo legal."""

    ticket: Ticket
    resumen: str
    emitido_en: datetime
    municipalidad: str
    foto_antes: bytes | None = None
    foto_despues: bytes | None = None
    url_seguimiento: str | None = None


def _a_hora_chile(fecha: datetime) -> datetime:
    """Convierte una fecha a zona horaria America/Santiago (asume UTC si es naive)."""
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(ZONA_CHILE)


def formatear_fecha_es(fecha: datetime) -> str:
    """Formatea una fecha en español chileno sin depender del locale (ej. '6 de diciembre de 2026')."""
    local = _a_hora_chile(fecha)
    return f"{local.day} de {MESES_ES[local.month - 1]} de {local.year}"


def formatear_fecha_hora_chile(fecha: datetime) -> str:
    """Formatea fecha y hora en hora de Chile con patrón 'dd-mm-aaaa HH:MM'."""
    return _a_hora_chile(fecha).strftime("%d-%m-%Y %H:%M")


def numero_oficio(ticket_id: int, emitido_en: datetime) -> str:
    """Genera el folio institucional 'GR-<año>-<id con 5 dígitos>' usando el año en hora de Chile."""
    anio = _a_hora_chile(emitido_en).year
    return f"GR-{anio}-{ticket_id:05d}"


def _convertir_a_rgb(imagen: Image.Image) -> Image.Image:
    """Convierte una imagen a RGB componiendo canales alfa sobre fondo blanco."""
    tiene_alfa = imagen.mode in ("RGBA", "LA", "PA") or (
        imagen.mode == "P" and "transparency" in imagen.info
    )
    if tiene_alfa:
        rgba = imagen.convert("RGBA")
        fondo = Image.new("RGB", rgba.size, (255, 255, 255))
        fondo.paste(rgba, mask=rgba.getchannel("A"))
        return fondo
    if imagen.mode != "RGB":
        return imagen.convert("RGB")
    return imagen


def foto_data_uri(contenido: bytes | None, *, lado_max: int = 1000) -> str | None:
    """Normaliza una imagen a JPEG data URI <= lado_max px; devuelve None si es inválida."""
    if not contenido or lado_max <= 0:
        return None
    try:
        with Image.open(BytesIO(contenido)) as original:
            orientada = ImageOps.exif_transpose(original)
            rgb = _convertir_a_rgb(orientada)
            rgb.thumbnail((lado_max, lado_max), Image.Resampling.LANCZOS)
            salida = BytesIO()
            rgb.save(salida, format="JPEG", quality=80, optimize=True)
        codificada = base64.b64encode(salida.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{codificada}"
    except Exception:
        return None


def _contexto_oficio(datos: DatosOficio) -> dict[str, Any]:
    """Construye el contexto seguro para la plantilla (omite datos privados como reporter_phone)."""
    ticket = datos.ticket
    folio = numero_oficio(ticket.id, datos.emitido_en)

    lat_str = f"{ticket.lat:.5f}"
    lng_str = f"{ticket.lng:.5f}"
    url_mapa = (
        f"https://www.openstreetmap.org/?mlat={lat_str}&mlon={lng_str}"
        f"#map=18/{lat_str}/{lng_str}"
    )

    direccion = (
        ticket.direccion.strip()
        if ticket.direccion and ticket.direccion.strip()
        else "Sin dirección registrada"
    )

    analisis_ctx: dict[str, str] | None = None
    if ticket.analisis is not None:
        analisis = ticket.analisis
        analisis_ctx = {
            "contacto": DESCRIPCION_CONTACTO[analisis.contacto].capitalize(),
            "tipo_linea": ETIQUETAS_TIPO_LINEA[analisis.tipo_linea],
            "follaje": ETIQUETAS_FOLLAJE[analisis.follaje],
            "confianza": f"{round(analisis.confianza * 100)}%",
            "descripcion": analisis.descripcion,
        }

    nivel_codigo: NivelRiesgo | None = (
        ticket.riesgo_detalle.nivel if ticket.riesgo_detalle is not None else ticket.riesgo
    )
    nivel_riesgo = ETIQUETAS_NIVEL[nivel_codigo] if nivel_codigo is not None else "No disponible"
    clase_riesgo = CLASES_RIESGO[nivel_codigo] if nivel_codigo is not None else "riesgo-nd"

    riesgo_detalle_ctx: dict[str, str] | None = None
    if ticket.riesgo_detalle is not None:
        rd = ticket.riesgo_detalle
        riesgo_detalle_ctx = {
            "indice": f"{rd.indice:.2f}",
            "puntaje_visual": f"{rd.puntaje_visual:.2f}",
            "factor_viento": f"×{rd.factor_viento:.1f}",
            "factor_lluvia": f"×{rd.factor_lluvia:.1f}",
        }

    explicacion_riesgo = (
        explicar_riesgo(ticket.riesgo_detalle, ticket.clima, ticket.analisis)
        if ticket.riesgo_detalle is not None and ticket.clima is not None
        else None
    )

    jurisdiccion = (
        ETIQUETAS_JURISDICCION[ticket.jurisdiccion]
        if ticket.jurisdiccion is not None
        else "No disponible"
    )

    clima_ctx: dict[str, str] | None = None
    if ticket.clima is not None:
        clima = ticket.clima
        fuente = "Open-Meteo" if clima.fuente == "open-meteo" else clima.fuente
        clima_ctx = {
            "rafaga_max": f"{clima.rafaga_max_kmh:.1f} km/h",
            "hora_rafaga_max": formatear_fecha_hora_chile(clima.hora_rafaga_max),
            "precipitacion": f"{clima.precipitacion_total_mm:.1f} mm",
            "horizonte": f"{clima.horizonte_h} h",
            "fuente": fuente,
            "consultado_en": formatear_fecha_hora_chile(clima.consultado_en),
        }

    empresa = (
        f"Empresa N° {ticket.empresa_id}" if ticket.empresa_id is not None else "No asignada"
    )
    fecha_cierre = (
        formatear_fecha_hora_chile(ticket.closed_at or ticket.updated_at)
        if ticket.estado == "cerrado"
        else "Pendiente"
    )

    resumen_normalizado = datos.resumen.replace("\r\n", "\n").replace("\r", "\n")
    resumen_lineas = resumen_normalizado.split("\n")

    url_seguimiento = (
        datos.url_seguimiento.strip()
        if datos.url_seguimiento and datos.url_seguimiento.strip()
        else None
    )

    return {
        "municipalidad": datos.municipalidad,
        "numero_oficio": folio,
        "fecha_emision": formatear_fecha_es(datos.emitido_en),
        "ticket_id": ticket.id,
        "fecha_reporte": formatear_fecha_hora_chile(ticket.created_at),
        "direccion": direccion,
        "coordenadas": f"{lat_str}, {lng_str}",
        "url_mapa": url_mapa,
        "canal": "WhatsApp (reporte ciudadano)",
        "analisis": analisis_ctx,
        "nivel_riesgo": nivel_riesgo,
        "clase_riesgo": clase_riesgo,
        "riesgo_detalle": riesgo_detalle_ctx,
        "explicacion_riesgo": explicacion_riesgo,
        "jurisdiccion": jurisdiccion,
        "clima": clima_ctx,
        "estado": ETIQUETAS_ESTADO[ticket.estado],
        "empresa": empresa,
        "fecha_cierre": fecha_cierre,
        "foto_antes_uri": foto_data_uri(datos.foto_antes),
        "foto_despues_uri": foto_data_uri(datos.foto_despues),
        "resumen_lineas": resumen_lineas,
        "url_seguimiento": url_seguimiento,
    }


def renderizar_html(datos: DatosOficio) -> str:
    """Renderiza el oficio como HTML con autoescape activado."""
    plantilla = _ENTORNO_JINJA.get_template(_PLANTILLA_OFICIO)
    return plantilla.render(**_contexto_oficio(datos))


def html_a_pdf(html: str) -> bytes:
    """Convierte HTML a bytes PDF usando xhtml2pdf; lanza ErrorPDF ante cualquier fallo."""
    destino = BytesIO()
    try:
        resultado = pisa.CreatePDF(html, dest=destino, encoding="utf-8")
    except Exception as exc:
        raise ErrorPDF(f"Error inesperado al generar el PDF: {exc}") from exc

    if getattr(resultado, "err", 0):
        raise ErrorPDF(f"xhtml2pdf reportó {resultado.err} error(es) al generar el PDF")

    contenido = destino.getvalue()
    if not contenido.startswith(b"%PDF"):
        raise ErrorPDF("La salida generada no corresponde a un documento PDF válido")

    return contenido


def generar_pdf(datos: DatosOficio) -> bytes:
    """Genera los bytes finales del oficio PDF a partir de DatosOficio."""
    return html_a_pdf(renderizar_html(datos))
