"""Reportes pendientes de WhatsApp (tabla reportes_pendientes) y creación de tickets.

El vecino envía el video y la ubicación en mensajes separados y en cualquier orden.
Cada teléfono tiene como máximo un reporte abierto durante 10 minutos (expires_at lo fija
la base al insertar); cuando están los dos datos se crea el ticket y se borra el pendiente.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

import httpx

from app.config import settings
from app.contrato import Ticket
from app.services.supabase_client import SupabaseAPIError, SupabaseConfigError

TABLA = "reportes_pendientes"


@dataclass(frozen=True)
class Pendiente:
    phone: str
    video_url: str | None = None  # "wa-media:<id>": id del video en WhatsApp Cloud API
    lat: float | None = None
    lng: float | None = None
    direccion: str | None = None
    expires_at: datetime | None = None

    @property
    def tiene_video(self) -> bool:
        return bool(self.video_url)

    @property
    def tiene_ubicacion(self) -> bool:
        return self.lat is not None and self.lng is not None

    def vencido(self, ahora: datetime | None = None) -> bool:
        if self.expires_at is None:
            return False
        exp = (
            datetime.fromisoformat(self.expires_at)
            if isinstance(self.expires_at, str)
            else self.expires_at
        )
        return exp <= (ahora or datetime.now(timezone.utc))

    @classmethod
    def desde_fila(cls, fila: dict[str, Any]) -> Pendiente:
        vence = fila.get("expires_at")
        return cls(
            phone=fila["phone"],
            video_url=fila.get("video_url"),
            lat=fila.get("lat"),
            lng=fila.get("lng"),
            direccion=fila.get("direccion"),
            expires_at=datetime.fromisoformat(vence) if isinstance(vence, str) else vence,
        )


class ReportesRepo(Protocol):
    def obtener(self, phone: str) -> Pendiente | None: ...

    def guardar(self, phone: str, campos: dict[str, Any]) -> Pendiente: ...

    def borrar(self, phone: str) -> None: ...

    def crear_ticket(self, campos: dict[str, Any]) -> Ticket: ...


class SupabaseReportesRepo:
    """PostgREST con service_role (el backend escribe; RLS protege al frontend)."""

    def __init__(self, base_url: str | None = None, service_role_key: str | None = None, timeout: float = 15.0) -> None:
        self.base_url = (base_url or settings.supabase_url).rstrip("/")
        self.key = service_role_key or settings.supabase_service_role_key
        self.timeout = timeout
        if not self.base_url or not self.key:
            raise SupabaseConfigError("SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY deben estar configurados.")

    def _headers(self, **extra: str) -> dict[str, str]:
        return {"apikey": self.key, "Authorization": f"Bearer {self.key}", **extra}

    def _url(self, tabla: str) -> str:
        return f"{self.base_url}/rest/v1/{tabla}"

    def _pedir(self, metodo: str, tabla: str, **kw: Any) -> httpx.Response:
        try:
            r = httpx.request(metodo, self._url(tabla), timeout=self.timeout, **kw)
            r.raise_for_status()
            return r
        except httpx.HTTPError as exc:
            detalle = exc.response.text[:300] if isinstance(exc, httpx.HTTPStatusError) else str(exc)
            raise SupabaseAPIError(f"{metodo} {tabla}: {detalle}") from exc

    def obtener(self, phone: str) -> Pendiente | None:
        r = self._pedir("GET", TABLA, params={"phone": f"eq.{phone}", "select": "*"}, headers=self._headers())
        filas = r.json()
        return Pendiente.desde_fila(filas[0]) if filas else None

    def guardar(self, phone: str, campos: dict[str, Any]) -> Pendiente:
        # Upsert: en un insert, expires_at toma el default (now() + 10 min); en un update
        # solo cambian las columnas enviadas, así que la ventana no se alarga.
        r = self._pedir(
            "POST", TABLA,
            params={"on_conflict": "phone"},
            json={"phone": phone, **campos},
            headers=self._headers(**{
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates,return=representation",
            }),
        )
        return Pendiente.desde_fila(r.json()[0])

    def borrar(self, phone: str) -> None:
        self._pedir("DELETE", TABLA, params={"phone": f"eq.{phone}"}, headers=self._headers())

    def crear_ticket(self, campos: dict[str, Any]) -> Ticket:
        r = self._pedir(
            "POST", "tickets",
            json=campos,
            headers=self._headers(**{"Content-Type": "application/json", "Prefer": "return=representation"}),
        )
        return Ticket.model_validate(r.json()[0])


def get_reportes_repo() -> ReportesRepo:
    return SupabaseReportesRepo()
