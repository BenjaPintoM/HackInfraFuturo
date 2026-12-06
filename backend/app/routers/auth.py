"""Endpoint de respaldo para generar magic links sin depender del SMTP en la demo (#18)."""

from __future__ import annotations

import hmac
import re

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel

from app.config import settings
from app.services.auth_admin import (
    AuthAdminService,
    AuthUserNotFoundError,
    get_auth_admin_service,
)
from app.services.supabase_client import SupabaseAPIError

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class MagicLinkRequest(BaseModel):
    email: str
    redirect_to: str | None = None


class MagicLinkResponse(BaseModel):
    email: str
    action_link: str
    email_otp: str | None = None


def _require_admin_auth(x_tool_secret: str | None) -> None:
    expected = settings.tool_secret
    if expected:
        if not x_tool_secret or not hmac.compare_digest(x_tool_secret, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Header X-Tool-Secret inválido o ausente.",
            )
        return
    if not settings.demo:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configura TOOL_SECRET (o DEMO=1) para usar el respaldo de generateLink.",
        )


@router.post("/magic-link", response_model=MagicLinkResponse)
def generar_magic_link_respaldo(
    body: MagicLinkRequest,
    x_tool_secret: str | None = Header(default=None, alias="X-Tool-Secret"),
    auth_admin: AuthAdminService = Depends(get_auth_admin_service),
) -> MagicLinkResponse:
    """Genera un magic link / OTP vía Supabase Admin API (respaldo ante límites de SMTP)."""
    _require_admin_auth(x_tool_secret)
    email = body.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ingresa un correo electrónico válido.",
        )

    try:
        data = auth_admin.generate_magic_link(email, redirect_to=body.redirect_to)
    except AuthUserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return MagicLinkResponse.model_validate(data)
