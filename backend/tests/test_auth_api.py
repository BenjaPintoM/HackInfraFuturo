"""Tests para el endpoint de respaldo POST /api/auth/magic-link (#18)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.auth_admin import AuthUserNotFoundError, get_auth_admin_service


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


def test_magic_link_requiere_tool_secret_o_demo(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "tool_secret", "")
    monkeypatch.setattr(settings, "demo", False)
    resp = client.post("/api/auth/magic-link", json={"email": "muni@guardared.demo"})
    assert resp.status_code == 503


def test_magic_link_rechaza_tool_secret_invalido(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    assert (
        client.post("/api/auth/magic-link", json={"email": "muni@guardared.demo"}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/magic-link",
            json={"email": "muni@guardared.demo"},
            headers={"X-Tool-Secret": "malo"},
        ).status_code
        == 401
    )


def test_magic_link_ok_con_tool_secret(
    client: TestClient,
    auth_service: FakeAuthAdminService,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    resp = client.post(
        "/api/auth/magic-link",
        json={"email": "Muni@GuardaRed.demo"},
        headers={"X-Tool-Secret": "secreto-demo"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "muni@guardared.demo"
    assert data["action_link"].startswith("https://example.supabase.co/auth/v1/verify")
    assert data["email_otp"] == "123456"
    assert auth_service.calls == [("muni@guardared.demo", None)]


def test_magic_link_ok_en_modo_demo(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "tool_secret", "")
    monkeypatch.setattr(settings, "demo", True)
    resp = client.post("/api/auth/magic-link", json={"email": "muni@guardared.demo"})
    assert resp.status_code == 200


def test_magic_link_email_invalido_400(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    resp = client.post(
        "/api/auth/magic-link",
        json={"email": "no-es-correo"},
        headers={"X-Tool-Secret": "secreto-demo"},
    )
    assert resp.status_code == 400


def test_magic_link_usuario_inexistente_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    resp = client.post(
        "/api/auth/magic-link",
        json={"email": "desconocido@example.com"},
        headers={"X-Tool-Secret": "secreto-demo"},
    )
    assert resp.status_code == 404
