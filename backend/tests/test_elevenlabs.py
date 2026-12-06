"""Tests para el servicio de voz ElevenLabs y su disparo desde /api/tickets (#11, #16)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.contrato import Ticket
from app.main import app
from app.services.elevenlabs import (
    ELEVENLABS_OUTBOUND_URL,
    ELEVENLABS_SIGNED_URL,
    ElevenLabsAPIError,
    ElevenLabsConfigError,
    ElevenLabsVoiceService,
    build_dynamic_variables,
    get_voice_dispatcher,
)
from app.services.supabase_client import get_ticket_repo
from tests.test_tickets_api import InMemoryTicketRepo

EJEMPLOS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"


def _load_ticket(filename: str) -> Ticket:
    raw = json.loads((EJEMPLOS_DIR / filename).read_text(encoding="utf-8"))
    return Ticket.model_validate(raw)


class FakeVoiceDispatcher:
    def __init__(self) -> None:
        self.calls: list[tuple[int, str | None]] = []

    def disparar_llamada_despacho(
        self,
        ticket: Ticket,
        to_number: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append((ticket.id, to_number))
        return {"triggered": True, "response": {"conversation_id": "conv_demo_123"}}

    def obtener_sesion_web(self, ticket: Ticket) -> dict[str, Any]:
        return {
            "signed_url": "wss://api.elevenlabs.io/v1/convai/conversation?agent_id=agent_123&sig=xyz",
            "agent_id": "agent_123",
            "dynamic_variables": build_dynamic_variables(ticket),
        }


def test_build_dynamic_variables_con_ticket_critico(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "jefe_cuadrilla_empresa_id", 1)
    ticket = _load_ticket("ticket_critico.json")
    variables = build_dynamic_variables(ticket)
    assert variables["ticket_id"] == "42"
    assert variables["direccion"] == "Av. Los Aromos 1234, Temuco"
    assert variables["riesgo"] == "critico"
    assert variables["jurisdiccion"] == "electrica"
    assert variables["rafaga_max_kmh"] == "68.4"
    assert variables["empresa_id"] == "1"
    assert "media tensión" in variables["descripcion"]


def test_build_dynamic_variables_sin_riesgo_ni_jurisdiccion():
    ticket = _load_ticket("ticket_recibido.json")
    variables = build_dynamic_variables(ticket)
    assert variables["riesgo"] == "sin dato"
    assert variables["jurisdiccion"] == "sin dato"


def test_elevenlabs_no_configurado_no_hace_request(monkeypatch: pytest.MonkeyPatch):
    def fail_post(*args, **kwargs):
        raise AssertionError("No debería llamar a httpx.post sin configuración")

    monkeypatch.setattr(httpx, "post", fail_post)
    svc = ElevenLabsVoiceService(
        api_key="",
        agent_id="",
        agent_phone_number_id="",
        default_to_number="",
    )
    res = svc.disparar_llamada_despacho(_load_ticket("ticket_critico.json"))
    assert res == {"triggered": False, "reason": "unconfigured"}


def test_elevenlabs_dispara_llamada_ok(monkeypatch: pytest.MonkeyPatch):
    captured: dict[str, Any] = {}

    class FakeResponse:
        content = b'{"conversation_id": "conv_999"}'

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"conversation_id": "conv_999"}

    def fake_post(url: str, json: dict[str, Any], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)
    svc = ElevenLabsVoiceService(
        api_key="sk_test",
        agent_id="agent_123",
        agent_phone_number_id="phnum_456",
        default_to_number="+56911112222",
    )
    res = svc.disparar_llamada_despacho(_load_ticket("ticket_critico.json"))
    assert res["triggered"] is True
    assert res["response"]["conversation_id"] == "conv_999"
    assert captured["url"] == ELEVENLABS_OUTBOUND_URL
    assert captured["headers"]["xi-api-key"] == "sk_test"
    assert captured["json"]["agent_id"] == "agent_123"
    assert captured["json"]["agent_phone_number_id"] == "phnum_456"
    assert captured["json"]["to_number"] == "+56911112222"
    assert (
        captured["json"]["conversation_initiation_client_data"]["dynamic_variables"][
            "ticket_id"
        ]
        == "42"
    )


def test_elevenlabs_error_http_no_revienta(monkeypatch: pytest.MonkeyPatch):
    def fake_post(*args, **kwargs):
        raise httpx.ConnectError("timeout de red")

    monkeypatch.setattr(httpx, "post", fake_post)
    svc = ElevenLabsVoiceService(
        api_key="sk_test",
        agent_id="agent_123",
        agent_phone_number_id="phnum_456",
        default_to_number="+56911112222",
    )
    res = svc.disparar_llamada_despacho(_load_ticket("ticket_critico.json"))
    assert res["triggered"] is False
    assert "timeout de red" in res["reason"]


def test_aprobar_dispara_llamada_en_background(monkeypatch: pytest.MonkeyPatch):
    # Sin TOOL_SECRET (como en CI): no depende del .env local de quien corre las pruebas.
    monkeypatch.setattr(settings, "tool_secret", "")
    repo = InMemoryTicketRepo([_load_ticket("ticket_critico.json")])
    voice = FakeVoiceDispatcher()
    app.dependency_overrides[get_ticket_repo] = lambda: repo
    app.dependency_overrides[get_voice_dispatcher] = lambda: voice
    try:
        client = TestClient(app)
        resp = client.post("/api/tickets/42/aprobar")
        assert resp.status_code == 200
        assert resp.json()["estado"] == "aprobado"
        assert voice.calls == [(42, None)]
    finally:
        app.dependency_overrides.clear()


def test_reintentar_llamada_solo_en_aprobado(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    repo = InMemoryTicketRepo([_load_ticket("ticket_critico.json")])
    voice = FakeVoiceDispatcher()
    app.dependency_overrides[get_ticket_repo] = lambda: repo
    app.dependency_overrides[get_voice_dispatcher] = lambda: voice
    try:
        client = TestClient(app)
        # Sin X-Tool-Secret -> 401
        assert client.post("/api/tickets/42/llamar").status_code == 401

        # Todavía está en analizado -> 409
        assert (
            client.post(
                "/api/tickets/42/llamar",
                headers={"X-Tool-Secret": "secreto-demo"},
            ).status_code
            == 409
        )
        assert voice.calls == []

        # Aprobar -> dispara primera llamada
        assert client.post("/api/tickets/42/aprobar", headers={"X-Tool-Secret": "secreto-demo"}).status_code == 200
        assert len(voice.calls) == 1

        # Reintentar llamada en aprobado con secret -> 200 y dispara segunda llamada
        resp = client.post(
            "/api/tickets/42/llamar",
            headers={"X-Tool-Secret": "secreto-demo"},
        )
        assert resp.status_code == 200
        assert resp.json()["triggered"] is True
        assert len(voice.calls) == 2
    finally:
        app.dependency_overrides.clear()


def test_obtener_sesion_web_ok(monkeypatch: pytest.MonkeyPatch):
    captured: dict[str, Any] = {}

    class FakeResponse:
        content = b'{"signed_url": "wss://api.elevenlabs.io/v1/convai/conversation?sig=ok"}'

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"signed_url": "wss://api.elevenlabs.io/v1/convai/conversation?sig=ok"}

    def fake_get(url: str, params: dict[str, str], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["params"] = params
        captured["headers"] = headers
        return FakeResponse()

    monkeypatch.setattr(httpx, "get", fake_get)
    svc = ElevenLabsVoiceService(api_key="sk_test", agent_id="agent_123")
    sesion = svc.obtener_sesion_web(_load_ticket("ticket_critico.json"))
    assert sesion["signed_url"].startswith("wss://api.elevenlabs.io/")
    assert sesion["agent_id"] == "agent_123"
    assert sesion["dynamic_variables"]["ticket_id"] == "42"
    assert captured["url"] == ELEVENLABS_SIGNED_URL
    assert captured["params"] == {"agent_id": "agent_123"}
    assert captured["headers"] == {"xi-api-key": "sk_test"}


def test_obtener_sesion_web_sin_config_lanza_error():
    svc = ElevenLabsVoiceService(api_key="", agent_id="")
    with pytest.raises(ElevenLabsConfigError):
        svc.obtener_sesion_web(_load_ticket("ticket_critico.json"))


def test_obtener_sesion_web_error_http_lanza_api_error(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("caído")))
    svc = ElevenLabsVoiceService(api_key="sk_test", agent_id="agent_123")
    with pytest.raises(ElevenLabsAPIError):
        svc.obtener_sesion_web(_load_ticket("ticket_critico.json"))


def test_endpoint_voz_sesion_solo_en_aprobado(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    repo = InMemoryTicketRepo([_load_ticket("ticket_critico.json")])
    voice = FakeVoiceDispatcher()
    app.dependency_overrides[get_ticket_repo] = lambda: repo
    app.dependency_overrides[get_voice_dispatcher] = lambda: voice
    try:
        client = TestClient(app)
        # Todavía en analizado -> 409
        assert (
            client.post(
                "/api/tickets/42/voz-sesion",
                headers={"X-Tool-Secret": "secreto-demo"},
            ).status_code
            == 409
        )

        # Aprobar -> 200
        assert (
            client.post(
                "/api/tickets/42/aprobar",
                headers={"X-Tool-Secret": "secreto-demo"},
            ).status_code
            == 200
        )

        # Ahora /voz-sesion devuelve signed_url + dynamic_variables
        resp = client.post(
            "/api/tickets/42/voz-sesion",
            headers={"X-Tool-Secret": "secreto-demo"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ticket_id"] == 42
        assert body["signed_url"].startswith("wss://")
        assert body["dynamic_variables"]["ticket_id"] == "42"
    finally:
        app.dependency_overrides.clear()
