"""Contrato GuardaRed v1 — modelos Pydantic para el backend (FastAPI).

Fuente de verdad: contracts/contrato.schema.json. Este módulo debe reflejarlo
exactamente; tests/test_contrato.py lo verifica contra los ejemplos.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

# --- Enums ----------------------------------------------------------------

EstadoTicket = Literal["recibido", "analizado", "aprobado", "despachado", "cerrado", "descartado"]
Contacto = Literal["contacto", "cerca", "despejado"]
TipoLinea = Literal["media_tension", "baja_tension", "telecomunicaciones", "desconocida"]
Follaje = Literal["denso", "moderado", "ralo"]
NivelRiesgo = Literal["bajo", "medio", "critico"]
Jurisdiccion = Literal["municipal", "electrica"]
InsigniaCodigo = Literal[
    "primer_reporte",
    "primer_reporte_critico",
    "previsor",
    "podas_logradas",
]
TipoEventoPuntos = Literal[
    "reporte_aceptado",
    "bono_riesgo_medio",
    "bono_riesgo_critico",
    "co_reporte",
    "poda_verificada",
]


class _Estricto(BaseModel):
    # additionalProperties: false en el schema.
    model_config = ConfigDict(extra="forbid")


# --- Salida de IA y clima -------------------------------------------------


class AnalisisVision(_Estricto):
    """Salida de Mistral para los 3 fotogramas. Va tal cual a tickets.analisis."""

    escena_valida: bool
    contacto: Contacto
    tipo_linea: TipoLinea
    follaje: Follaje
    confianza: Annotated[float, Field(ge=0, le=1)]
    descripcion: Annotated[str, Field(min_length=1, max_length=200)]
    fotograma_principal: Annotated[int, Field(ge=0, le=2)]


class VerificacionDespeje(_Estricto):
    """Comparación antes/después de la poda (#14). Cierra el ticket si despejado y confiable."""

    despejado: bool
    confianza: Annotated[float, Field(ge=0, le=1)]
    descripcion: Annotated[str, Field(min_length=1, max_length=200)]


class Clima(_Estricto):
    """Resumen de Open-Meteo (72 h). Va a tickets.clima."""

    fuente: Literal["open-meteo"] = "open-meteo"
    horizonte_h: Literal[72] = 72
    rafaga_max_kmh: Annotated[float, Field(ge=0)]
    hora_rafaga_max: datetime
    precipitacion_total_mm: Annotated[float, Field(ge=0)]
    consultado_en: datetime


class RiesgoDetalle(_Estricto):
    """indice = puntaje_visual × factor_viento × factor_lluvia. Va a tickets.riesgo_detalle."""

    puntaje_visual: Annotated[float, Field(ge=0)]
    factor_viento: Annotated[float, Field(ge=0)]
    factor_lluvia: Annotated[float, Field(ge=0)]
    indice: Annotated[float, Field(ge=0)]
    nivel: NivelRiesgo


# --- Ticket ---------------------------------------------------------------

Lat = Annotated[float, Field(ge=-90, le=90)]
Lng = Annotated[float, Field(ge=-180, le=180)]


class Ticket(_Estricto):
    """Fila de la tabla tickets (lo que lee el dashboard)."""

    id: Annotated[int, Field(ge=1)]
    reporter_phone: Annotated[str, Field(pattern=r"^\+[1-9][0-9]{7,14}$")]  # E.164
    lat: Lat
    lng: Lng
    direccion: str | None
    comuna_id: int | None
    estado: EstadoTicket
    riesgo: NivelRiesgo | None
    riesgo_detalle: RiesgoDetalle | None
    jurisdiccion: Jurisdiccion | None
    analisis: AnalisisVision | None
    clima: Clima | None
    empresa_id: int | None
    foto_antes_url: str | None
    foto_despues_url: str | None
    oficio_url: str | None
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None = None
    verificacion: VerificacionDespeje | None = None

    def a_publico(self, *, puntos_otorgados: int | None = None) -> TicketPublico:
        """Proyección sin datos personales para la página de seguimiento."""
        datos = self.model_dump(include=set(TicketPublico.model_fields) - {"puntos_otorgados"})
        datos["puntos_otorgados"] = puntos_otorgados
        return TicketPublico.model_validate(datos)


class TicketPublico(_Estricto):
    """Respuesta de GET /api/tickets/{id}/publico. Sin teléfono ni análisis."""

    id: Annotated[int, Field(ge=1)]
    estado: EstadoTicket
    riesgo: NivelRiesgo | None
    direccion: str | None
    lat: Lat
    lng: Lng
    foto_antes_url: str | None
    foto_despues_url: str | None
    oficio_url: str | None
    created_at: datetime
    updated_at: datetime
    verificacion: VerificacionDespeje | None = None
    puntos_otorgados: Annotated[int, Field(ge=0)] | None = None


# --- Gamificación ciudadana (#61) -----------------------------------------


class Insignia(_Estricto):
    """Estado de una insignia en el perfil vecinal."""

    codigo: InsigniaCodigo
    desbloqueada: bool
    detalle: str | None = None


class EventoPuntos(_Estricto):
    """Registro del ledger de puntos mostrado en el historial del perfil vecinal."""

    ticket_id: Annotated[int, Field(ge=1)]
    tipo: TipoEventoPuntos
    descripcion: Annotated[str, Field(min_length=1, max_length=200)]
    puntos: Annotated[int, Field(ge=0)]
    created_at: datetime


class FilaRanking(_Estricto):
    """Fila pública de GET /api/vecinos/ranking (solo alias, sin teléfono)."""

    posicion: Annotated[int, Field(ge=1)]
    alias: Annotated[str, Field(min_length=1, max_length=60)]
    nivel: Annotated[str, Field(min_length=1, max_length=60)]
    puntos: Annotated[int, Field(ge=0)]


class PerfilVecino(_Estricto):
    """Respuesta de GET /api/vecinos/perfil/{token}. Sin teléfono."""

    alias: Annotated[str, Field(min_length=1, max_length=60)]
    comuna: str | None
    puntos: Annotated[int, Field(ge=0)]
    nivel: Annotated[str, Field(min_length=1, max_length=60)]
    siguiente_nivel: str | None
    puntos_para_siguiente: Annotated[int, Field(ge=0)]
    insignias: list[Insignia]
    historial: list[EventoPuntos]


# --- Máquina de estados ---------------------------------------------------

TRANSICIONES: dict[str, tuple[str, ...]] = {
    "recibido": ("analizado", "descartado"),  # sistema: pipeline IA
    "analizado": ("aprobado",),  # admin_municipal: "Aprobar despacho"
    "aprobado": ("despachado",),  # jefe_cuadrilla: acepta en la llamada (tool aceptar_orden)
    "despachado": ("cerrado",),  # sistema: IA verifica la foto del después
    "cerrado": (),
    "descartado": (),
}


class TransicionInvalida(ValueError):
    pass


def puede_transicionar(desde: EstadoTicket, hacia: EstadoTicket) -> bool:
    return hacia in TRANSICIONES[desde]


def validar_transicion(desde: EstadoTicket, hacia: EstadoTicket) -> None:
    """Úsala en cada endpoint que cambie el estado; FastAPI puede mapearla a 409."""
    if not puede_transicionar(desde, hacia):
        raise TransicionInvalida(f"No se puede pasar de '{desde}' a '{hacia}'")
