"""Repositorio de acceso a Supabase (PostgREST + Storage) usando httpx."""

from __future__ import annotations

import time
from typing import Any, Protocol

import httpx
from fastapi import HTTPException, status

from app.config import settings
from app.contrato import EstadoTicket, Ticket


class SupabaseConfigError(RuntimeError):
    """Faltan credenciales de Supabase en las variables de entorno."""


class SupabaseAPIError(RuntimeError):
    """Error al comunicarse con PostgREST o Storage de Supabase."""


class ConcurrentStateError(RuntimeError):
    """El estado del ticket cambió concurrentemente antes de aplicar el PATCH."""


class TicketRepository(Protocol):
    def get_ticket(self, ticket_id: int) -> Ticket | None: ...

    def update_ticket(
        self,
        ticket_id: int,
        fields: dict[str, Any],
        expected_estado: EstadoTicket | None = None,
    ) -> Ticket: ...

    def upload_foto_despues(
        self,
        ticket_id: int,
        content: bytes,
        content_type: str,
        ext: str,
    ) -> str: ...

    def upload_oficio(self, ticket_id: int, pdf: bytes) -> str: ...


class SupabaseTicketRepository:
    def __init__(
        self,
        base_url: str | None = None,
        service_role_key: str | None = None,
        bucket: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (base_url or settings.supabase_url).rstrip("/")
        self.service_role_key = service_role_key or settings.supabase_service_role_key
        self.bucket = bucket or settings.supabase_storage_bucket or "fotos"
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

    def get_ticket(self, ticket_id: int) -> Ticket | None:
        url = f"{self.base_url}/rest/v1/tickets"
        try:
            resp = httpx.get(
                url,
                params={"id": f"eq.{ticket_id}", "select": "*"},
                headers=self._headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error consultando ticket #{ticket_id}: {exc}") from exc

        rows = resp.json()
        if not rows:
            return None
        return Ticket.model_validate(rows[0])

    def update_ticket(
        self,
        ticket_id: int,
        fields: dict[str, Any],
        expected_estado: EstadoTicket | None = None,
    ) -> Ticket:
        url = f"{self.base_url}/rest/v1/tickets"
        params: dict[str, str] = {"id": f"eq.{ticket_id}"}
        if expected_estado is not None:
            params["estado"] = f"eq.{expected_estado}"

        headers = {
            **self._headers,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        try:
            resp = httpx.patch(
                url,
                params=params,
                json=fields,
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error actualizando ticket #{ticket_id}: {exc}") from exc

        rows = resp.json()
        if not rows:
            if expected_estado is not None:
                raise ConcurrentStateError(
                    f"El ticket #{ticket_id} ya no está en estado '{expected_estado}'."
                )
            raise SupabaseAPIError(f"Ticket #{ticket_id} no encontrado al actualizar.")
        return Ticket.model_validate(rows[0])

    def upload_foto_despues(
        self,
        ticket_id: int,
        content: bytes,
        content_type: str,
        ext: str,
    ) -> str:
        return self._subir(
            f"despues/{ticket_id}.{ext}",
            content,
            content_type,
            f"Error subiendo foto del después para ticket #{ticket_id}",
        )

    def upload_oficio(self, ticket_id: int, pdf: bytes) -> str:
        """Sube (o reemplaza) oficios/<id>.pdf y devuelve su URL pública versionada."""
        return self._subir(
            f"oficios/{ticket_id}.pdf",
            pdf,
            "application/pdf",
            f"Error subiendo oficio del ticket #{ticket_id}",
        )

    def _subir(self, object_path: str, content: bytes, content_type: str, error: str) -> str:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{object_path}"
        headers = {
            **self._headers,
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        try:
            resp = httpx.post(
                url,
                content=content,
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"{error}: {exc}") from exc

        # ?v= evita que el navegador o la CDN sirvan la versión anterior tras un reemplazo.
        version = int(time.time())
        return f"{self.base_url}/storage/v1/object/public/{self.bucket}/{object_path}?v={version}"


def get_ticket_repo() -> TicketRepository:
    try:
        return SupabaseTicketRepository()
    except SupabaseConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
