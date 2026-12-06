"""Tests para el endpoint de respaldo POST /api/auth/magic-link (#18)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.auth_admin import (
    AuthUserNotFoundError,
    SupabaseAuthAdminService,
    get_auth_admin_service,
)


class FakeAuthAdminService:
    def __init__(self, valid_emails: set[str]) -> None:
        self.valid_emails = valid_emails
        self.calls: list[tuple[str, str | None]] = []

    def generate_magic_link(
        self,
        email: str,
        redirect_to: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append((email, redirect_to))
        if email not in self.valid_emails:
            raise AuthUserNotFoundError(f"No existe cuenta para {email}")
        return {
            "email": email,
            "action_link": f"https://example.supabase.co/auth/v1/verify?token=abc&email={email}",
            "email_otp": "123456",
        }


@pytest.fixture
def auth_service() -> FakeAuthAdminService:
    return FakeAuthAdminService({"muni@guardared.demo"})


@pytest.fixture
def client(auth_service: FakeAuthAdminService):
    app.dependency_overrides[get_auth_admin_service] = lambda: auth_service
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_magic_link_requiere_admin_secret_incluso_en_modo_demo(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "admin_secret", "")
    monkeypatch.setattr(settings, "demo", True)
    resp = client.post("/api/auth/magic-link", json={"email": "muni@guardared.demo"})
    assert resp.status_code == 503


def test_magic_link_rechaza_admin_secret_invalido(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "admin_secret", "admin-secreto")
    assert (
        client.post("/api/auth/magic-link", json={"email": "muni@guardared.demo"}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/magic-link",
            json={"email": "muni@guardared.demo"},
            headers={"X-Admin-Secret": "malo"},
        ).status_code
        == 401
    )


def test_magic_link_ok_con_admin_secret(
    client: TestClient,
    auth_service: FakeAuthAdminService,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "admin_secret", "admin-secreto")
    monkeypatch.setattr(settings, "app_base_url", "https://guardared.cl")
    resp = client.post(
        "/api/auth/magic-link",
        json={
            "email": "Muni@GuardaRed.demo",
            "redirect_to": "https://guardared.cl/auth/callback",
        },
        headers={"X-Admin-Secret": "admin-secreto"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "muni@guardared.demo"
    assert data["action_link"].startswith("https://example.supabase.co/auth/v1/verify")
    assert data["email_otp"] == "123456"
    assert auth_service.calls == [
        ("muni@guardared.demo", "https://guardared.cl/auth/callback")
    ]


def test_magic_link_rechaza_redirect_to_externo_400(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "admin_secret", "admin-secreto")
    monkeypatch.setattr(settings, "app_base_url", "https://guardared.cl")
    resp = client.post(
        "/api/auth/magic-link",
        json={
            "email": "muni@guardared.demo",
            "redirect_to": "https://evil.example.com/steal",
        },
        headers={"X-Admin-Secret": "admin-secreto"},
    )
    assert resp.status_code == 400


def test_magic_link_email_invalido_400(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "admin_secret", "admin-secreto")
    resp = client.post(
        "/api/auth/magic-link",
        json={"email": "no-es-correo"},
        headers={"X-Admin-Secret": "admin-secreto"},
    )
    assert resp.status_code == 400


def test_magic_link_usuario_inexistente_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "admin_secret", "admin-secreto")
    resp = client.post(
        "/api/auth/magic-link",
        json={"email": "desconocido@example.com"},
        headers={"X-Admin-Secret": "admin-secreto"},
    )
    assert resp.status_code == 404


@respx.mock
def test_supabase_generate_link_envia_redirect_to_en_la_raiz():
    """GoTrue ignora `options.redirect_to`; si no va en la raíz el enlace cae en el Site URL."""
    ruta = respx.post("https://x.supabase.co/auth/v1/admin/generate_link").mock(
        return_value=httpx.Response(
            200, json={"action_link": "https://x.supabase.co/auth/v1/verify?token=t", "email_otp": "123456"}
        )
    )
    servicio = SupabaseAuthAdminService(
        base_url="https://x.supabase.co", service_role_key="srk", app_base_url="https://guardared.test/"
    )

    datos = servicio.generate_magic_link("muni@guardared.demo")

    enviado = json.loads(ruta.calls.last.request.content)
    assert enviado["redirect_to"] == "https://guardared.test/auth/callback"
    assert "options" not in enviado
    assert datos["email_otp"] == "123456"
