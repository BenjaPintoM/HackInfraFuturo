"""Servicio de respaldo de autenticación usando Supabase Auth Admin generate_link."""

from __future__ import annotations

from typing import Any, Protocol

import httpx
from fastapi import HTTPException, status

from app.config import settings
from app.services.supabase_client import SupabaseAPIError, SupabaseConfigError


class AuthUserNotFoundError(RuntimeError):
    """El correo no corresponde a ninguna cuenta institucional registrada."""


class AuthAdminService(Protocol):
    def generate_magic_link(
        self,
        email: str,
        redirect_to: str | None = None,
    ) -> dict[str, Any]: ...


class SupabaseAuthAdminService:
    def __init__(
        self,
        base_url: str | None = None,
        service_role_key: str | None = None,
        app_base_url: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (base_url or settings.supabase_url).rstrip("/")
        self.service_role_key = service_role_key or settings.supabase_service_role_key
        self.app_base_url = (app_base_url or settings.app_base_url).rstrip("/")
        self.timeout = timeout

        if not self.base_url or not self.service_role_key:
            raise SupabaseConfigError(
                "SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY deben estar configurados."
            )

    def generate_magic_link(
        self,
        email: str,
        redirect_to: str | None = None,
    ) -> dict[str, Any]:
        """Invoca POST /auth/v1/admin/generate_link (equivalente a auth.admin.generateLink)."""
        target_redirect = redirect_to or f"{self.app_base_url}/auth/callback"
        url = f"{self.base_url}/auth/v1/admin/generate_link"
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Content-Type": "application/json",
        }
        # La API REST de GoTrue lee `redirect_to` en la raíz del cuerpo; dentro de
        # `options` (forma del SDK de JS) se ignora y el enlace cae en el Site URL.
        payload = {
            "type": "magiclink",
            "email": email,
            "redirect_to": target_redirect,
        }
        try:
            resp = httpx.post(url, json=payload, headers=headers, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error generando magic link en Supabase: {exc}") from exc

        if resp.status_code == 404 or (
            resp.status_code == 422 and "not found" in resp.text.lower()
        ):
            raise AuthUserNotFoundError(
                f"No existe una cuenta institucional registrada para '{email}'."
            )
        try:
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(
                f"Supabase Auth devolvió HTTP {resp.status_code}: {resp.text[:200]}"
            ) from exc

        data = resp.json() if resp.content else {}
        props = data.get("properties") if isinstance(data.get("properties"), dict) else data
        action_link = props.get("action_link") or data.get("action_link")
        email_otp = props.get("email_otp") or data.get("email_otp")
        if not action_link:
            raise SupabaseAPIError("Supabase Auth no devolvió action_link en la respuesta.")

        return {
            "email": email,
            "action_link": action_link,
            "email_otp": email_otp,
        }


def get_auth_admin_service() -> AuthAdminService:
    try:
        return SupabaseAuthAdminService()
    except SupabaseConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
