"""Motor de gamificación ciudadana: puntos, niveles, insignias y ranking (#61).

Arquitectura:
- Las reglas puras (`haversine_metros`, `es_duplicado`, `nivel_y_avance`,
  `calcular_recompensas`, `validar_alias`, `generar_token_perfil`) no hacen I/O
  y se testean de forma determinista sin red.
- El ledger `eventos_puntos` tiene `unique (phone, ticket_id, tipo)` para
  garantizar idempotencia ante reintentos de webhooks o reprocesos.
- El teléfono nunca sale del backend: los endpoints públicos exponen solo
  `alias`, `nivel`, `puntos`, `insignias` e `historial`, y el perfil se accede
  mediante un token HMAC no reversible.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import math
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Protocol

import httpx
from fastapi import HTTPException, status

from app.config import settings
from app.contrato import (
    EventoPuntos,
    FilaRanking,
    Insignia,
    InsigniaCodigo,
    PerfilVecino,
    Ticket,
    TipoEventoPuntos,
)
from app.services.supabase_client import SupabaseAPIError, SupabaseConfigError

logger = logging.getLogger(__name__)

# --- Reglas de juego (deben coincidir con web/src/lib/gamificacion.ts) ------

PUNTOS_ACEPTADO = 10
PUNTOS_BONO_MEDIO = 5
PUNTOS_BONO_CRITICO = 15
PUNTOS_PODA_VERIFICADA = 20
PUNTOS_CO_REPORTE = 3

LIMITE_DIARIO_REPORTES = 5
DISTANCIA_DUPLICADO_M = 30.0
DIAS_DUPLICADO = 7
RAFAGA_PREVISOR_KMH = 50.0
PODAS_PARA_INSIGNIA = 3

NIVELES: tuple[tuple[int, str], ...] = (
    (0, "Vecino atento"),
    (50, "Vigía del barrio"),
    (150, "Guardián de la red"),
    (400, "GuardaRed de oro"),
)

ORDEN_INSIGNIAS: tuple[InsigniaCodigo, ...] = (
    "primer_reporte",
    "primer_reporte_critico",
    "previsor",
    "podas_logradas",
)

NOMBRE_INSIGNIA: dict[InsigniaCodigo, str] = {
    "primer_reporte": "Primer reporte",
    "primer_reporte_critico": "Primer reporte crítico",
    "previsor": "Previsor",
    "podas_logradas": f"{PODAS_PARA_INSIGNIA} podas logradas",
}

DESCRIPCION_EVENTO: dict[TipoEventoPuntos, str] = {
    "reporte_aceptado": "Aceptado por IA",
    "bono_riesgo_medio": "Bono de riesgo medio",
    "bono_riesgo_critico": "Bono de riesgo crítico",
    "co_reporte": "Co-reporte validado",
    "poda_verificada": "Poda verificada",
}

ESTADOS_ABIERTOS: frozenset[str] = frozenset(
    {"recibido", "analizado", "aprobado", "despachado"}
)

EventoGamificacion = Literal["analizado", "descartado", "cerrado"]

_ALFABETO_ALIAS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_RE_ALIAS_VALIDO = re.compile(r"^[A-Za-zÁÉÍÓÚáéíóúÑñÜü0-9 ._-]+$")
_PALABRAS_PROHIBIDAS: frozenset[str] = frozenset(
    {
        "admin",
        "administrador",
        "guardared",
        "huevon",
        "weon",
        "wn",
        "ctm",
        "conchetumare",
        "puta",
        "puto",
        "mierda",
        "maricon",
        "culiao",
        "qlo",
        "pico",
        "zorra",
        "concha",
        "verga",
        "pendejo",
        "idiota",
        "estupido",
        "fuck",
        "shit",
        "bitch",
        "asshole",
    }
)

_DEV_FALLBACK_SECRET = "guardared-dev-gamificacion-secret"


class AliasInvalido(ValueError):
    """El alias propuesto por el vecino no cumple las reglas de formato o moderación."""


# --- Estructuras de datos ---------------------------------------------------


@dataclass(frozen=True)
class VecinoRegistro:
    phone: str
    alias: str
    perfil_token: str
    comuna_id: int | None
    puntos: int
    nivel: str
    created_at: datetime


@dataclass(frozen=True)
class EventoPuntosRegistro:
    ticket_id: int
    tipo: TipoEventoPuntos
    puntos: int
    created_at: datetime


@dataclass(frozen=True)
class InsigniaOtorgada:
    codigo: InsigniaCodigo
    detalle: str | None = None
    ticket_id: int | None = None


@dataclass(frozen=True)
class CalculoRecompensa:
    eventos: tuple[tuple[TipoEventoPuntos, int], ...]
    insignias: tuple[tuple[InsigniaCodigo, str | None], ...]
    es_co_reporte: bool = False
    limite_diario_alcanzado: bool = False

    @property
    def puntos_totales(self) -> int:
        return sum(p for _, p in self.eventos)


@dataclass(frozen=True)
class ResultadoGamificacion:
    puntos_ganados: int
    total_puntos: int
    nivel: str
    insignias_nuevas: tuple[InsigniaCodigo, ...]
    perfil_url: str
    es_co_reporte: bool = False
    limite_diario_alcanzado: bool = False


# --- Reglas puras (sin red ni base de datos) --------------------------------


def _resolver_secreto(secret: str | None = None) -> str:
    if secret:
        return secret
    for candidato in (
        settings.gamificacion_secret,
        settings.admin_secret,
        settings.tool_secret,
    ):
        if candidato and candidato.strip():
            return candidato.strip()
    logger.warning(
        "GAMIFICACION_SECRET/ADMIN_SECRET/TOOL_SECRET vacíos; usando secreto de desarrollo para tokens de perfil."
    )
    return _DEV_FALLBACK_SECRET


def generar_token_perfil(phone: str, *, secret: str | None = None) -> str:
    """Genera un token HMAC determinista y no reversible para `/vecino/{token}`."""
    clave = _resolver_secreto(secret)
    digest = hmac.new(
        clave.encode("utf-8"),
        f"perfil:{phone.strip()}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return digest[:24]


def alias_por_defecto(phone: str, *, secret: str | None = None) -> str:
    """Genera un alias público tipo 'Vecino 7K2P' sin exponer dígitos del teléfono."""
    clave = _resolver_secreto(secret)
    digest = hmac.new(
        clave.encode("utf-8"),
        f"alias:{phone.strip()}".encode("utf-8"),
        hashlib.sha256,
    ).digest()
    codigo = "".join(_ALFABETO_ALIAS[b % len(_ALFABETO_ALIAS)] for b in digest[:4])
    return f"Vecino {codigo}"


def _normalizar_para_filtro(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c)
    )
    return re.sub(r"[^a-z0-9\s]", " ", sin_tildes)


def validar_alias(raw: str) -> str:
    """Valida y limpia un alias propuesto por el vecino (longitud, formato, privacidad y filtro)."""
    limpio = " ".join((raw or "").strip().split())
    if len(limpio) < 2:
        raise AliasInvalido("El alias debe tener al menos 2 caracteres (ej. ALIAS Vecina Sol).")
    if len(limpio) > 30:
        raise AliasInvalido("El alias puede tener como máximo 30 caracteres.")
    if not _RE_ALIAS_VALIDO.match(limpio):
        raise AliasInvalido("Usa solo letras, números, espacios o guiones en tu alias.")
    if sum(ch.isdigit() for ch in limpio) >= 7:
        raise AliasInvalido("No incluyas números de teléfono en tu alias público.")
    palabras = set(_normalizar_para_filtro(limpio).split())
    if palabras & _PALABRAS_PROHIBIDAS:
        raise AliasInvalido("Ese alias no está permitido. Elige otro nombre para el ranking.")
    return limpio


def nivel_y_avance(puntos: int) -> tuple[str, str | None, int]:
    """Devuelve `(nivel_actual, siguiente_nivel, puntos_para_siguiente)`."""
    pts = max(0, int(puntos))
    idx = 0
    for i, (desde, _) in enumerate(NIVELES):
        if pts >= desde:
            idx = i
    nivel_actual = NIVELES[idx][1]
    if idx + 1 >= len(NIVELES):
        return nivel_actual, None, 0
    siguiente_desde, siguiente_nombre = NIVELES[idx + 1]
    return nivel_actual, siguiente_nombre, max(0, siguiente_desde - pts)


def haversine_metros(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distancia geodésica en metros entre dos coordenadas WGS84."""
    radio_tierra_m = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * radio_tierra_m * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def es_duplicado(
    ticket: Ticket,
    tickets_abiertos: Sequence[Ticket],
    *,
    ahora: datetime | None = None,
) -> bool:
    """True si existe otro ticket abierto anterior a < 30 m y < 7 días."""
    referencia = ahora or ticket.created_at
    if referencia.tzinfo is None:
        referencia = referencia.replace(tzinfo=timezone.utc)
    ventana_s = DIAS_DUPLICADO * 86400.0

    for otro in tickets_abiertos:
        if otro.id == ticket.id or otro.estado not in ESTADOS_ABIERTOS:
            continue
        creado = otro.created_at
        if creado.tzinfo is None:
            creado = creado.replace(tzinfo=timezone.utc)
        # Solo los tickets anteriores cuentan como originales (evita marcar ambos en paralelo)
        if creado > referencia or (creado == referencia and otro.id > ticket.id):
            continue
        delta_s = (referencia - creado).total_seconds()
        if delta_s >= ventana_s:
            continue
        if haversine_metros(ticket.lat, ticket.lng, otro.lat, otro.lng) < DISTANCIA_DUPLICADO_M:
            return True
    return False


def calcular_recompensas(
    ticket: Ticket,
    evento: EventoGamificacion,
    *,
    reportes_premiados_hoy: int = 0,
    es_co_reporte: bool = False,
    insignias_existentes: frozenset[InsigniaCodigo] | set[InsigniaCodigo] = frozenset(),
    podas_previas: int = 0,
) -> CalculoRecompensa:
    """Calcula de forma pura los eventos de puntos e insignias nuevas para una transición."""
    if evento == "descartado":
        return CalculoRecompensa(eventos=(), insignias=())

    eventos: list[tuple[TipoEventoPuntos, int]] = []
    insignias: list[tuple[InsigniaCodigo, str | None]] = []

    if evento == "analizado":
        if reportes_premiados_hoy >= LIMITE_DIARIO_REPORTES:
            return CalculoRecompensa(
                eventos=(),
                insignias=(),
                es_co_reporte=es_co_reporte,
                limite_diario_alcanzado=True,
            )

        if es_co_reporte:
            eventos.append(("co_reporte", PUNTOS_CO_REPORTE))
        else:
            eventos.append(("reporte_aceptado", PUNTOS_ACEPTADO))
            if ticket.riesgo == "medio":
                eventos.append(("bono_riesgo_medio", PUNTOS_BONO_MEDIO))
            elif ticket.riesgo == "critico":
                eventos.append(("bono_riesgo_critico", PUNTOS_BONO_CRITICO))

        if "primer_reporte" not in insignias_existentes:
            insignias.append(("primer_reporte", None))
        if (
            not es_co_reporte
            and ticket.riesgo == "critico"
            and "primer_reporte_critico" not in insignias_existentes
        ):
            insignias.append(("primer_reporte_critico", None))
        if (
            not es_co_reporte
            and ticket.clima is not None
            and ticket.clima.rafaga_max_kmh > RAFAGA_PREVISOR_KMH
            and "previsor" not in insignias_existentes
        ):
            insignias.append(
                ("previsor", f"Ráfaga de {round(ticket.clima.rafaga_max_kmh)} km/h")
            )

        return CalculoRecompensa(
            eventos=tuple(eventos),
            insignias=tuple(insignias),
            es_co_reporte=es_co_reporte,
            limite_diario_alcanzado=False,
        )

    if evento == "cerrado":
        eventos.append(("poda_verificada", PUNTOS_PODA_VERIFICADA))
        total_podas = podas_previas + 1
        if total_podas >= PODAS_PARA_INSIGNIA and "podas_logradas" not in insignias_existentes:
            insignias.append(("podas_logradas", f"{PODAS_PARA_INSIGNIA} de {PODAS_PARA_INSIGNIA} podas"))
        return CalculoRecompensa(eventos=tuple(eventos), insignias=tuple(insignias))

    return CalculoRecompensa(eventos=(), insignias=())


def build_perfil_url(token: str, app_base_url: str | None = None) -> str:
    base = (app_base_url or settings.app_base_url).rstrip("/")
    return f"{base}/vecino/{token}"


def _nombre_comuna(comuna_id: int | None) -> str | None:
    if settings.comuna_nombre_por_defecto.strip():
        return settings.comuna_nombre_por_defecto.strip()
    muni = (settings.oficio_municipalidad or "").strip()
    for prefijo in ("Ilustre Municipalidad de ", "Municipalidad de "):
        if muni.lower().startswith(prefijo.lower()):
            nombre = muni[len(prefijo) :].strip()
            if nombre:
                return nombre
    return f"Comuna #{comuna_id}" if comuna_id is not None else None


# --- Repositorio (Protocol + implementación Supabase PostgREST) -------------


class GamificacionRepo(Protocol):
    def asegurar_vecino(
        self,
        phone: str,
        alias: str,
        perfil_token: str,
        comuna_id: int | None,
    ) -> VecinoRegistro: ...

    def obtener_vecino_por_phone(self, phone: str) -> VecinoRegistro | None: ...

    def obtener_vecino_por_token(self, token: str) -> VecinoRegistro | None: ...

    def actualizar_alias(self, phone: str, alias: str) -> VecinoRegistro: ...

    def contar_reportes_premiados_hoy(self, phone: str, desde_utc: datetime) -> int: ...

    def listar_tickets_abiertos_recientes(self, desde_utc: datetime) -> list[Ticket]: ...

    def contar_podas_cerradas(self, phone: str) -> int: ...

    def listar_insignias_vecino(self, phone: str) -> list[InsigniaOtorgada]: ...

    def insertar_eventos(
        self,
        phone: str,
        ticket_id: int,
        eventos: Sequence[tuple[TipoEventoPuntos, int]],
    ) -> list[EventoPuntosRegistro]: ...

    def insertar_insignias(
        self,
        phone: str,
        ticket_id: int,
        insignias: Sequence[tuple[InsigniaCodigo, str | None]],
    ) -> list[InsigniaOtorgada]: ...

    def listar_eventos_vecino(self, phone: str, limite: int = 20) -> list[EventoPuntosRegistro]: ...

    def sumar_puntos_ticket(self, ticket_id: int) -> int: ...

    def obtener_ranking(self, comuna_id: int | None = None, limite: int = 10) -> list[FilaRanking]: ...


def _parse_dt(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw
    s = str(raw).replace("Z", "+00:00")
    return datetime.fromisoformat(s)


def _row_a_vecino(row: dict[str, Any]) -> VecinoRegistro:
    return VecinoRegistro(
        phone=str(row["phone"]),
        alias=str(row["alias"]),
        perfil_token=str(row.get("perfil_token") or generar_token_perfil(str(row["phone"]))),
        comuna_id=row.get("comuna_id"),
        puntos=int(row.get("puntos") or 0),
        nivel=str(row.get("nivel") or "Vecino atento"),
        created_at=_parse_dt(row.get("created_at") or datetime.now(timezone.utc)),
    )


class SupabaseGamificacionRepository:
    """Acceso a las tablas de gamificación en Supabase PostgREST con service_role."""

    def __init__(
        self,
        base_url: str | None = None,
        service_role_key: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = (base_url or settings.supabase_url).rstrip("/")
        self.service_role_key = service_role_key or settings.supabase_service_role_key
        self.timeout = timeout
        if not self.base_url or not self.service_role_key:
            raise SupabaseConfigError(
                "SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY deben estar configurados."
            )

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
        }

    def _get(self, tabla: str, params: dict[str, str], contexto: str) -> list[dict[str, Any]]:
        try:
            resp = httpx.get(
                f"{self.base_url}/rest/v1/{tabla}",
                params=params,
                headers=self._headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, list) else []
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error {contexto}: {exc}") from exc

    def _post(
        self,
        tabla: str,
        payload: dict[str, Any] | list[dict[str, Any]],
        *,
        params: dict[str, str] | None = None,
        prefer: str = "return=representation",
        contexto: str,
    ) -> list[dict[str, Any]]:
        headers = {
            **self._headers,
            "Content-Type": "application/json",
            "Prefer": prefer,
        }
        try:
            resp = httpx.post(
                f"{self.base_url}/rest/v1/{tabla}",
                params=params or {},
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json() if resp.content else []
            return data if isinstance(data, list) else [data]
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error {contexto}: {exc}") from exc

    def _patch(
        self,
        tabla: str,
        params: dict[str, str],
        payload: dict[str, Any],
        *,
        contexto: str,
    ) -> list[dict[str, Any]]:
        headers = {
            **self._headers,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        try:
            resp = httpx.patch(
                f"{self.base_url}/rest/v1/{tabla}",
                params=params,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json() if resp.content else []
            return data if isinstance(data, list) else [data]
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error {contexto}: {exc}") from exc

    def obtener_vecino_por_phone(self, phone: str) -> VecinoRegistro | None:
        rows = self._get(
            "vecinos",
            {"phone": f"eq.{phone}", "select": "*"},
            "consultando vecino",
        )
        return _row_a_vecino(rows[0]) if rows else None

    def obtener_vecino_por_token(self, token: str) -> VecinoRegistro | None:
        rows = self._get(
            "vecinos",
            {"perfil_token": f"eq.{token}", "select": "*"},
            "consultando perfil vecinal",
        )
        return _row_a_vecino(rows[0]) if rows else None

    def asegurar_vecino(
        self,
        phone: str,
        alias: str,
        perfil_token: str,
        comuna_id: int | None,
    ) -> VecinoRegistro:
        existente = self.obtener_vecino_por_phone(phone)
        if existente is not None:
            patch: dict[str, Any] = {}
            if not existente.perfil_token or existente.perfil_token != perfil_token:
                patch["perfil_token"] = perfil_token
            if existente.comuna_id is None and comuna_id is not None:
                patch["comuna_id"] = comuna_id
            if patch:
                updated = self._patch(
                    "vecinos",
                    {"phone": f"eq.{phone}"},
                    patch,
                    contexto="completando perfil de vecino",
                )
                if updated:
                    return _row_a_vecino(updated[0])
            return existente

        rows = self._post(
            "vecinos",
            {
                "phone": phone,
                "alias": alias,
                "perfil_token": perfil_token,
                "comuna_id": comuna_id,
            },
            params={"on_conflict": "phone"},
            prefer="resolution=ignore-duplicates,return=representation",
            contexto="creando vecino",
        )
        if rows:
            return _row_a_vecino(rows[0])
        creado = self.obtener_vecino_por_phone(phone)
        if creado is None:
            raise SupabaseAPIError("No se pudo recuperar el vecino recién creado.")
        return creado

    def actualizar_alias(self, phone: str, alias: str) -> VecinoRegistro:
        rows = self._patch(
            "vecinos",
            {"phone": f"eq.{phone}"},
            {"alias": alias},
            contexto="actualizando alias de vecino",
        )
        if not rows:
            raise SupabaseAPIError("Vecino no encontrado al actualizar alias.")
        return _row_a_vecino(rows[0])

    def contar_reportes_premiados_hoy(self, phone: str, desde_utc: datetime) -> int:
        rows = self._get(
            "eventos_puntos",
            {
                "phone": f"eq.{phone}",
                "tipo": "in.(reporte_aceptado,co_reporte)",
                "created_at": f"gte.{desde_utc.isoformat()}",
                "select": "ticket_id",
            },
            "contando reportes premiados hoy",
        )
        return len({r["ticket_id"] for r in rows if "ticket_id" in r})

    def listar_tickets_abiertos_recientes(self, desde_utc: datetime) -> list[Ticket]:
        rows = self._get(
            "tickets",
            {
                "estado": "in.(recibido,analizado,aprobado,despachado)",
                "created_at": f"gte.{desde_utc.isoformat()}",
                "select": "*",
            },
            "listando tickets abiertos recientes",
        )
        tickets: list[Ticket] = []
        for row in rows:
            try:
                tickets.append(Ticket.model_validate(row))
            except Exception:
                continue
        return tickets

    def contar_podas_cerradas(self, phone: str) -> int:
        rows = self._get(
            "eventos_puntos",
            {
                "phone": f"eq.{phone}",
                "tipo": "eq.poda_verificada",
                "select": "id",
            },
            "contando podas cerradas",
        )
        return len(rows)

    def listar_insignias_vecino(self, phone: str) -> list[InsigniaOtorgada]:
        rows = self._get(
            "vecino_insignias",
            {"phone": f"eq.{phone}", "select": "codigo,detalle,ticket_id"},
            "listando insignias del vecino",
        )
        return [
            InsigniaOtorgada(
                codigo=r["codigo"],
                detalle=r.get("detalle"),
                ticket_id=r.get("ticket_id"),
            )
            for r in rows
            if r.get("codigo") in NOMBRE_INSIGNIA
        ]

    def insertar_eventos(
        self,
        phone: str,
        ticket_id: int,
        eventos: Sequence[tuple[TipoEventoPuntos, int]],
    ) -> list[EventoPuntosRegistro]:
        if not eventos:
            return []
        payload = [
            {
                "phone": phone,
                "ticket_id": ticket_id,
                "tipo": tipo,
                "puntos": puntos,
            }
            for tipo, puntos in eventos
        ]
        rows = self._post(
            "eventos_puntos",
            payload,
            params={"on_conflict": "phone,ticket_id,tipo"},
            prefer="resolution=ignore-duplicates,return=representation",
            contexto="registrando eventos de puntos",
        )
        return [
            EventoPuntosRegistro(
                ticket_id=int(r["ticket_id"]),
                tipo=r["tipo"],
                puntos=int(r["puntos"]),
                created_at=_parse_dt(r.get("created_at") or datetime.now(timezone.utc)),
            )
            for r in rows
        ]

    def insertar_insignias(
        self,
        phone: str,
        ticket_id: int,
        insignias: Sequence[tuple[InsigniaCodigo, str | None]],
    ) -> list[InsigniaOtorgada]:
        if not insignias:
            return []
        payload = [
            {
                "phone": phone,
                "codigo": codigo,
                "ticket_id": ticket_id,
                "detalle": detalle,
            }
            for codigo, detalle in insignias
        ]
        rows = self._post(
            "vecino_insignias",
            payload,
            params={"on_conflict": "phone,codigo"},
            prefer="resolution=ignore-duplicates,return=representation",
            contexto="otorgando insignias",
        )
        return [
            InsigniaOtorgada(
                codigo=r["codigo"],
                detalle=r.get("detalle"),
                ticket_id=r.get("ticket_id"),
            )
            for r in rows
        ]

    def listar_eventos_vecino(self, phone: str, limite: int = 20) -> list[EventoPuntosRegistro]:
        rows = self._get(
            "eventos_puntos",
            {
                "phone": f"eq.{phone}",
                "select": "ticket_id,tipo,puntos,created_at",
                "order": "created_at.desc,id.desc",
                "limit": str(limite),
            },
            "listando historial de puntos",
        )
        return [
            EventoPuntosRegistro(
                ticket_id=int(r["ticket_id"]),
                tipo=r["tipo"],
                puntos=int(r["puntos"]),
                created_at=_parse_dt(r["created_at"]),
            )
            for r in rows
            if r.get("tipo") in DESCRIPCION_EVENTO
        ]

    def sumar_puntos_ticket(self, ticket_id: int) -> int:
        rows = self._get(
            "eventos_puntos",
            {"ticket_id": f"eq.{ticket_id}", "select": "puntos"},
            f"sumando puntos del ticket #{ticket_id}",
        )
        return sum(int(r.get("puntos") or 0) for r in rows)

    def obtener_ranking(self, comuna_id: int | None = None, limite: int = 10) -> list[FilaRanking]:
        if comuna_id is not None:
            rows = self._get(
                "ranking_comunal",
                {
                    "comuna_id": f"eq.{comuna_id}",
                    "select": "posicion,alias,nivel,puntos",
                    "order": "posicion.asc",
                    "limit": str(limite),
                },
                "consultando ranking comunal",
            )
            return [
                FilaRanking(
                    posicion=int(r["posicion"]),
                    alias=str(r["alias"]),
                    nivel=str(r["nivel"]),
                    puntos=int(r["puntos"]),
                )
                for r in rows
            ]

        # Sin filtro de comuna: ordenar globalmente y numerar 1..N sin posiciones duplicadas.
        rows = self._get(
            "ranking_comunal",
            {
                "select": "alias,nivel,puntos",
                "order": "puntos.desc,alias.asc",
                "limit": str(limite),
            },
            "consultando ranking general",
        )
        return [
            FilaRanking(
                posicion=idx,
                alias=str(r["alias"]),
                nivel=str(r["nivel"]),
                puntos=int(r["puntos"]),
            )
            for idx, r in enumerate(rows, start=1)
        ]


# --- Servicio de aplicación -------------------------------------------------


class GamificacionService:
    """Orquesta reglas puras, persistencia idempotente, perfil público y comandos WhatsApp."""

    def __init__(
        self,
        repo: GamificacionRepo,
        *,
        secret: str | None = None,
        app_base_url: str | None = None,
        ahora: datetime | None = None,
    ) -> None:
        self.repo = repo
        self.secret = secret
        self.app_base_url = app_base_url
        self._ahora_fijo = ahora

    def _ahora(self) -> datetime:
        return self._ahora_fijo or datetime.now(timezone.utc)

    def _asegurar_vecino(self, phone: str, comuna_id: int | None = None) -> VecinoRegistro:
        return self.repo.asegurar_vecino(
            phone=phone,
            alias=alias_por_defecto(phone, secret=self.secret),
            perfil_token=generar_token_perfil(phone, secret=self.secret),
            comuna_id=comuna_id if comuna_id is not None else settings.comuna_id_por_defecto,
        )

    def registrar(self, ticket: Ticket, evento: EventoGamificacion) -> ResultadoGamificacion:
        """Aplica las reglas para `analizado`, `descartado` o `cerrado` de forma idempotente."""
        ahora = self._ahora()
        vecino = self._asegurar_vecino(ticket.reporter_phone, ticket.comuna_id)
        perfil_url = build_perfil_url(vecino.perfil_token, self.app_base_url)

        if evento == "descartado":
            return ResultadoGamificacion(
                puntos_ganados=0,
                total_puntos=vecino.puntos,
                nivel=vecino.nivel,
                insignias_nuevas=(),
                perfil_url=perfil_url,
            )

        insignias_actuales = {
            ins.codigo for ins in self.repo.listar_insignias_vecino(ticket.reporter_phone)
        }
        reportes_hoy = 0
        co_reporte = False
        podas_previas = 0

        if evento == "analizado":
            inicio_dia = ahora.astimezone(timezone.utc).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            reportes_hoy = self.repo.contar_reportes_premiados_hoy(
                ticket.reporter_phone, inicio_dia
            )
            desde_duplicado = ahora - timedelta(days=DIAS_DUPLICADO)
            abiertos = self.repo.listar_tickets_abiertos_recientes(desde_duplicado)
            co_reporte = es_duplicado(ticket, abiertos, ahora=ahora)
        elif evento == "cerrado":
            podas_previas = self.repo.contar_podas_cerradas(ticket.reporter_phone)

        calculo = calcular_recompensas(
            ticket,
            evento,
            reportes_premiados_hoy=reportes_hoy,
            es_co_reporte=co_reporte,
            insignias_existentes=insignias_actuales,
            podas_previas=podas_previas,
        )

        insertados = self.repo.insertar_eventos(
            ticket.reporter_phone, ticket.id, calculo.eventos
        )
        puntos_ganados = sum(e.puntos for e in insertados)

        insignias_nuevas: tuple[InsigniaCodigo, ...] = ()
        if calculo.insignias and insertados:
            creadas = self.repo.insertar_insignias(
                ticket.reporter_phone, ticket.id, calculo.insignias
            )
            insignias_nuevas = tuple(ins.codigo for ins in creadas)

        # Leer vecino actualizado (el trigger en Postgres recalcula puntos y nivel)
        vecino_actualizado = self.repo.obtener_vecino_por_phone(ticket.reporter_phone) or vecino
        return ResultadoGamificacion(
            puntos_ganados=puntos_ganados,
            total_puntos=vecino_actualizado.puntos,
            nivel=vecino_actualizado.nivel,
            insignias_nuevas=insignias_nuevas,
            perfil_url=perfil_url,
            es_co_reporte=calculo.es_co_reporte,
            limite_diario_alcanzado=calculo.limite_diario_alcanzado,
        )

    def obtener_ranking(self, comuna_id: int | None = None, limite: int = 10) -> list[FilaRanking]:
        return self.repo.obtener_ranking(comuna_id=comuna_id, limite=limite)

    def obtener_perfil_por_token(self, token: str) -> PerfilVecino | None:
        limpio = token.strip()
        if not limpio:
            return None
        vecino = self.repo.obtener_vecino_por_token(limpio)
        if vecino is None:
            return None

        otorgadas = {
            ins.codigo: ins for ins in self.repo.listar_insignias_vecino(vecino.phone)
        }
        podas = self.repo.contar_podas_cerradas(vecino.phone)

        insignias: list[Insignia] = []
        for codigo in ORDEN_INSIGNIAS:
            reg = otorgadas.get(codigo)
            if reg is not None:
                detalle = reg.detalle
                if codigo == "podas_logradas" and not detalle:
                    detalle = f"{min(podas, PODAS_PARA_INSIGNIA)} de {PODAS_PARA_INSIGNIA} podas"
                insignias.append(Insignia(codigo=codigo, desbloqueada=True, detalle=detalle))
            else:
                detalle = (
                    f"{min(podas, PODAS_PARA_INSIGNIA)} de {PODAS_PARA_INSIGNIA} podas"
                    if codigo == "podas_logradas"
                    else None
                )
                insignias.append(Insignia(codigo=codigo, desbloqueada=False, detalle=detalle))

        eventos = self.repo.listar_eventos_vecino(vecino.phone, limite=25)
        historial = [
            EventoPuntos(
                ticket_id=e.ticket_id,
                tipo=e.tipo,
                descripcion=DESCRIPCION_EVENTO[e.tipo],
                puntos=e.puntos,
                created_at=e.created_at,
            )
            for e in eventos
        ]

        nivel_actual, siguiente_nivel, faltan = nivel_y_avance(vecino.puntos)
        return PerfilVecino(
            alias=vecino.alias,
            comuna=_nombre_comuna(vecino.comuna_id),
            puntos=vecino.puntos,
            nivel=nivel_actual,
            siguiente_nivel=siguiente_nivel,
            puntos_para_siguiente=faltan,
            insignias=insignias,
            historial=historial,
        )

    def puntos_ticket(self, ticket_id: int) -> int:
        return self.repo.sumar_puntos_ticket(ticket_id)

    def obtener_resumen_whatsapp(self, phone: str) -> str:
        vecino = self._asegurar_vecino(phone)
        nivel_actual, siguiente, faltan = nivel_y_avance(vecino.puntos)
        insignias = self.repo.listar_insignias_vecino(phone)
        perfil_url = build_perfil_url(vecino.perfil_token, self.app_base_url)

        lineas = [
            f"GuardaRed — Tu puntaje ({vecino.alias})",
            f"Puntos: {vecino.puntos} pts · Nivel: {nivel_actual}",
        ]
        if siguiente:
            lineas.append(f"Te faltan {faltan} pts para {siguiente}.")
        else:
            lineas.append("Alcanzaste el nivel máximo.")
        if insignias:
            nombres = ", ".join(NOMBRE_INSIGNIA[i.codigo] for i in insignias)
            lineas.append(f"Insignias ({len(insignias)}/{len(ORDEN_INSIGNIAS)}): {nombres}")
        lineas.append(f"Ver tu perfil: {perfil_url}")
        lineas.append('Puedes cambiar tu nombre en el ranking escribiendo: ALIAS <nombre>')
        return "\n".join(lineas)

    def cambiar_alias_whatsapp(self, phone: str, nuevo_alias_raw: str) -> str:
        try:
            nuevo_alias = validar_alias(nuevo_alias_raw)
        except AliasInvalido as exc:
            return f"No pudimos cambiar tu alias: {exc}"

        self._asegurar_vecino(phone)
        actualizado = self.repo.actualizar_alias(phone, nuevo_alias)
        perfil_url = build_perfil_url(actualizado.perfil_token, self.app_base_url)
        return (
            f"✅ Tu alias público ahora es *{actualizado.alias}*.\n"
            f"Tu teléfono sigue siendo privado. Perfil: {perfil_url}"
        )


def formatear_resumen_puntos(resultado: ResultadoGamificacion | None) -> str | None:
    """Genera una línea corta de puntos/nivel/insignias para anexar al WhatsApp."""
    if resultado is None or resultado.puntos_ganados <= 0:
        return None
    partes = [f"+{resultado.puntos_ganados} pts", f"Nivel: {resultado.nivel}"]
    if resultado.es_co_reporte:
        partes[0] += " (co-reporte)"
    if resultado.insignias_nuevas:
        nombres = ", ".join(NOMBRE_INSIGNIA[c] for c in resultado.insignias_nuevas)
        partes.append(f"Insignia: {nombres}")
    return f"⭐ {' · '.join(partes)}\nTu perfil: {resultado.perfil_url}"


def registrar(
    ticket: Ticket,
    evento: EventoGamificacion,
    *,
    service: GamificacionService | None = None,
) -> ResultadoGamificacion | None:
    """Hook principal para pipeline y cierre: nunca propaga excepciones al flujo del ticket."""
    try:
        svc = service or get_gamificacion_service_opcional()
        if svc is None:
            return None
        return svc.registrar(ticket, evento)
    except Exception as exc:
        logger.warning(
            "Error registrando gamificación (%s) para ticket #%s: %s",
            evento,
            ticket.id,
            exc,
        )
        return None


def get_gamificacion_service() -> GamificacionService:
    try:
        return GamificacionService(SupabaseGamificacionRepository())
    except SupabaseConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def get_gamificacion_service_opcional() -> GamificacionService | None:
    """Devuelve el servicio o `None` si Supabase no está configurado (útil en hooks/tests)."""
    try:
        return GamificacionService(SupabaseGamificacionRepository())
    except SupabaseConfigError:
        return None
