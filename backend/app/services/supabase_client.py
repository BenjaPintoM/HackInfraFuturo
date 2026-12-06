"""Repositorio de acceso a Supabase (PostgREST + Storage) usando httpx."""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from app.config import settings
from app.contrato import Ticket


class SupabaseConfigError(RuntimeError):
    """Faltan credenciales de Supabase en las variables de entorno."""


class SupabaseAPIError(RuntimeError):
    """Error al comunicarse con PostgREST o Storage de Supabase."""


class TicketRepository(Protocol):
    def get_ticket(self, ticket_id: int) -> Ticket | None: ...

    def update_ticket(self, ticket_id: int, fields: dict[str, Any]) -> Ticket: ...

    def upload_foto_despues(
        self,
        ticket_id: int,
        content: bytes,
        content_type: str,
        ext: str,
    ) -> str: ...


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

    def update_ticket(self, ticket_id: int, fields: dict[str, Any]) -> Ticket:
        url = f"{self.base_url}/rest/v1/tickets"
        headers = {
            **self._headers,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        try:
            resp = httpx.patch(
                url,
                params={"id": f"eq.{ticket_id}"},
                json=fields,
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error actualizando ticket #{ticket_id}: {exc}") from exc

        rows = resp.json()
        if not rows:
            raise SupabaseAPIError(f"Ticket #{ticket_id} no encontrado al actualizar.")
        return Ticket.model_validate(rows[0])

    def upload_foto_despues(
        self,
        ticket_id: int,
        content: bytes,
        content_type: str,
        ext: str,
    ) -> str:
        object_path = f"despues/{ticket_id}.{ext}"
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
            raise SupabaseAPIError(
                f"Error subiendo foto del después para ticket #{ticket_id}: {exc}"
            ) from exc

        return f"{self.base_url}/storage/v1/object/public/{self.bucket}/{object_path}"


def get_ticket_repo() -> TicketRepository:
    return SupabaseTicketRepository()
