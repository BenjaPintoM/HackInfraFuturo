"""Redacción del resumen del oficio PDF (#15) con el modelo de texto de Gemini.

El modelo solo redacta a partir de los hechos del ticket que se le entregan: no inventa
datos ni recibe el teléfono del vecino. Usa los mismos proveedores en cascada que la visión
(VISION_PROVIDERS), pero con su modelo de texto (GEMINI_TEXT_MODEL / MISTRAL_TEXT_MODEL).
Si la IA falla, `resumen_respaldo` arma un texto determinista para que el oficio salga igual.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from typing import Any

import httpx

from app.config import settings
from app.contrato import Ticket
from app.ia.riesgo import DESCRIPCION_CONTACTO, ETIQUETAS_NIVEL
from app.ia.vision import Proveedor, en_cascada, proveedores_configurados

log = logging.getLogger(__name__)

LARGO_MIN = 80
LARGO_MAX = 750  # con más texto el pie del oficio pasa a una segunda página

PROMPT_SISTEMA = """\
Eres un redactor de la Dirección de Aseo y Ornato de una municipalidad chilena.
Redactas el párrafo de resumen de un oficio que respalda una poda preventiva de
vegetación junto a un tendido eléctrico.

Reglas:
- Usa SOLO los hechos del JSON entregado. No inventes nombres, cifras, fechas ni normas legales.
- Español formal de Chile, tercera persona, tono administrativo y sobrio.
- Un solo párrafo de 3 a 5 oraciones (máximo 700 caracteres), sin títulos, viñetas ni markdown.
- Menciona: el riesgo detectado y por qué (contacto o cercanía de la vegetación y el pronóstico
  de viento y lluvia), la intervención realizada y su verificación con la fotografía posterior.
- Si un dato no viene en el JSON, omítelo; no escribas "no disponible".
"""

TIPO_LINEA = {
    "media_tension": "media tensión",
    "baja_tension": "baja tensión",
    "telecomunicaciones": "telecomunicaciones",
    "desconocida": "tipo no determinado",
}


def proveedores_texto() -> list[Proveedor]:
    """Los proveedores de VISION_PROVIDERS, cada uno con su modelo de texto."""
    modelos = {"gemini": settings.gemini_text_model, "mistral": settings.mistral_text_model}
    return [replace(p, modelo=modelos.get(p.nombre, p.modelo)) for p in proveedores_configurados()]


def hechos_ticket(ticket: Ticket) -> dict[str, Any]:
    """Los datos del ticket que el modelo puede usar. Sin teléfono ni URLs."""
    hechos: dict[str, Any] = {
        "ticket": ticket.id,
        "direccion": ticket.direccion,
        "estado": ticket.estado,
        "fecha_reporte": ticket.created_at.isoformat(),
    }
    if ticket.estado == "cerrado":
        hechos["fecha_cierre"] = ticket.updated_at.isoformat()
    if ticket.analisis is not None:
        a = ticket.analisis
        hechos["analisis_imagen"] = {
            "situacion": DESCRIPCION_CONTACTO[a.contacto],
            "tipo_linea": TIPO_LINEA[a.tipo_linea],
            "follaje": a.follaje,
            "descripcion": a.descripcion,
            "confianza": round(a.confianza, 2),
        }
    if ticket.riesgo_detalle is not None:
        d = ticket.riesgo_detalle
        hechos["riesgo"] = {
            "nivel": ETIQUETAS_NIVEL[d.nivel],
            "indice": d.indice,
            "puntaje_visual": d.puntaje_visual,
            "factor_viento": d.factor_viento,
            "factor_lluvia": d.factor_lluvia,
        }
    if ticket.clima is not None:
        c = ticket.clima
        hechos["pronostico_72h"] = {
            "rafaga_max_kmh": c.rafaga_max_kmh,
            "precipitacion_total_mm": c.precipitacion_total_mm,
            "fuente": "Open-Meteo",
        }
    if ticket.jurisdiccion is not None:
        hechos["jurisdiccion"] = "municipal" if ticket.jurisdiccion == "municipal" else "empresa eléctrica"
    hechos["verificacion"] = (
        "fotografía posterior verificada por IA: tendido despejado"
        if ticket.estado == "cerrado"
        else "intervención pendiente de verificación"
    )
    return hechos


def construir_payload(ticket: Ticket, modelo: str) -> dict[str, Any]:
    return {
        "model": modelo,
        "temperature": 0.2,
        "max_tokens": 400,
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {
                "role": "user",
                "content": "Hechos del ticket:\n" + json.dumps(hechos_ticket(ticket), ensure_ascii=False, indent=1),
            },
        ],
    }


def parsear(respuesta: dict[str, Any]) -> str:
    """Texto de la respuesta, limpio. ValueError si no sirve (cuenta como salida inválida)."""
    texto = respuesta["choices"][0]["message"]["content"]
    if isinstance(texto, list):
        texto = "".join(b.get("text", "") for b in texto)
    texto = " ".join(str(texto).replace("*", "").replace("#", "").split())
    if len(texto) < LARGO_MIN:
        raise ValueError(f"Resumen demasiado corto ({len(texto)} caracteres)")
    if len(texto) > LARGO_MAX:
        corte = texto[:LARGO_MAX].rsplit(". ", 1)[0]
        texto = corte if corte.endswith(".") else corte + "."
    return texto


def redactar_resumen(
    ticket: Ticket,
    *,
    http: httpx.Client | None = None,
    proveedores: list[Proveedor] | None = None,
    intentos: int = 2,
) -> str:
    """Párrafo de resumen del oficio. Lanza ErrorConfiguracion/ErrorServicioIA/ErrorVision."""
    return en_cascada(
        lambda prov: construir_payload(ticket, prov.modelo),
        parsear,
        http=http,
        proveedores=proveedores if proveedores is not None else proveedores_texto(),
        intentos=intentos,
    )


def resumen_respaldo(ticket: Ticket) -> str:
    """Resumen determinista si la IA no está disponible."""
    lugar = ticket.direccion or f"las coordenadas {ticket.lat:.5f}, {ticket.lng:.5f}"
    partes = [f"Mediante reporte ciudadano recibido por WhatsApp (Ticket #{ticket.id}) se informó vegetación junto al tendido eléctrico en {lugar}."]
    if ticket.analisis is not None:
        partes.append(
            f"El análisis de las imágenes constató {DESCRIPCION_CONTACTO[ticket.analisis.contacto]} "
            f"en una línea de {TIPO_LINEA[ticket.analisis.tipo_linea]}."
        )
    if ticket.riesgo_detalle is not None and ticket.clima is not None:
        partes.append(
            f"Considerando ráfagas pronosticadas de hasta {ticket.clima.rafaga_max_kmh:.0f} km/h y "
            f"{ticket.clima.precipitacion_total_mm:.1f} mm de lluvia en 72 horas, el riesgo se calificó como "
            f"{ETIQUETAS_NIVEL[ticket.riesgo_detalle.nivel].lower()} (índice {ticket.riesgo_detalle.indice:.2f})."
        )
    if ticket.estado == "cerrado":
        partes.append("La poda preventiva fue ejecutada y el despeje del tendido se verificó con la fotografía posterior.")
    return " ".join(partes)
